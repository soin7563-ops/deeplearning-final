"""2단계: 1단계를 통과한 전체 분자에 LightGBM 활성 모델을 적용한다.

깔때기의 두 번째 칸이다. 분자당 비용이 지문 생성 + 트리 추론뿐이라 수백만 개에
적용할 수 있고, 여기서 상위 후보만 남겨 비싼 그래프 신경망·도킹으로 넘긴다.

학습에 쓰인 분자(experiment/known_actives_chembl_ids.txt)는 버리지 않고
known_active 열로 표시만 한다. 이 분자들이 상위에 몰리는지 보면 깔때기가
실제로 활성 분자를 끌어올리는지 검증할 수 있다(농축 검증).

출력(experiment/)
  stage2_scored_top.csv   상위 후보(점수·물성·골격·known_active 표시)
  counts_stage2.csv       단계별 개수
  stage2_score_histogram.csv  전체 점수 분포(그림용 집계)
"""
import argparse, csv, json, os, time
from collections import Counter
from multiprocessing import Pool, cpu_count

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")
MODELS = os.path.join(HERE, "models")
SRC = os.path.join(EXP, "stage1_pass.csv")

TOP_N = 50000
CHUNK = 20000
BINS = np.arange(2.0, 12.01, 0.1)

_GEN = None
_DESC = None


def _init():
    """워커마다 지문 생성기와 기술자 함수를 한 번만 만든다."""
    global _GEN, _DESC
    from rdkit import RDLogger, Chem
    from rdkit.Chem import rdFingerprintGenerator, Descriptors as D, Crippen, Lipinski as L
    RDLogger.DisableLog("rdApp.*")
    spec = json.load(open(os.path.join(MODELS, "lgbm_feature_spec.json"), encoding="utf-8"))
    _GEN = rdFingerprintGenerator.GetMorganGenerator(
        radius=spec["fp_radius"], fpSize=spec["fp_bits"])
    _DESC = [
        ("MW", D.MolWt), ("cLogP", Crippen.MolLogP), ("HBD", L.NumHDonors),
        ("HBA", L.NumHAcceptors), ("TPSA", D.TPSA), ("RotB", L.NumRotatableBonds),
        ("Rings", lambda m: m.GetRingInfo().NumRings()),
        ("ArRings", lambda m: sum(1 for r in m.GetRingInfo().AtomRings()
                                  if all(m.GetAtomWithIdx(i).GetIsAromatic() for i in r))),
        ("HeavyAtoms", lambda m: m.GetNumHeavyAtoms()),
        ("FracCSP3", D.FractionCSP3), ("MolMR", Crippen.MolMR),
        ("HeteroAtoms", lambda m: sum(1 for a in m.GetAtoms()
                                      if a.GetSymbol() not in ("C", "H"))),
    ]
    assert [n for n, _ in _DESC] == spec["descriptors"], "기술자 목록이 학습과 다르다"


def featurise(chunk):
    from rdkit import Chem, DataStructs
    rows, feats = [], []
    for rec in chunk:
        m = Chem.MolFromSmiles(rec["smiles"])
        if m is None:
            continue
        arr = np.zeros((_GEN.GetOptions().fpSize,), dtype=np.int8)
        DataStructs.ConvertToNumpyArray(_GEN.GetFingerprint(m), arr)
        feats.append(np.concatenate([arr.astype(np.float32),
                                     np.array([fn(m) for _, fn in _DESC],
                                              dtype=np.float32)]))
        rows.append(rec)
    if not rows:
        return [], None
    return rows, np.vstack(feats)


def stream():
    with open(SRC, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        buf = []
        for rec in r:
            buf.append(rec)
            if len(buf) >= CHUNK:
                yield buf
                buf = []
        if buf:
            yield buf


def main():
    import lightgbm as lgb
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=max(1, cpu_count() - 4))
    ap.add_argument("--top", type=int, default=TOP_N)
    a = ap.parse_args()

    booster = lgb.Booster(model_file=os.path.join(MODELS, "lgbm_activity.txt"))
    known = set(open(os.path.join(EXP, "known_actives_chembl_ids.txt"),
                     encoding="utf-8").read().split())
    print(f"알려진 활성 분자 {len(known):,}개를 표시 대상으로 불러왔다")

    import heapq
    heap = []
    hist = np.zeros(len(BINS) - 1, dtype=np.int64)
    n_in = n_scored = 0
    t0 = time.time()

    with Pool(a.workers, initializer=_init) as pool:
        for rows, X in pool.imap(featurise, stream(), chunksize=1):
            n_in += len(rows)
            if X is None:
                continue
            pred = booster.predict(X, num_threads=2)
            n_scored += len(pred)
            hist += np.histogram(pred, bins=BINS)[0]
            for rec, p in zip(rows, pred):
                # 점수가 똑같은 분자가 컷오프에 걸리면, 어느 쪽이 남는지가
                # 워커 완료 순서에 따라 달라진다. 그러면 다시 돌릴 때 결과가
                # 바뀐다. 점수가 같을 때는 ID로 정해 늘 같은 집합이 남게 한다.
                item = (float(p), rec["id"])
                if len(heap) < a.top:
                    heapq.heappush(heap, (item[0], item[1], rec))
                elif item > (heap[0][0], heap[0][1]):
                    heapq.heapreplace(heap, (item[0], item[1], rec))
            if n_scored % 200000 < CHUNK:
                el = time.time() - t0
                print(f"  {n_scored:>9,}개 점수 · {el:6.1f}s · "
                      f"{n_scored/max(el,1e-9):,.0f}개/s", flush=True)

    # 점수가 같으면 ID 순으로 적어, 다시 돌려도 파일이 똑같이 나오게 한다.
    top = sorted(heap, key=lambda t: (-t[0], t[1]))
    cut = top[-1][0] if top else float("nan")
    print(f"\n점수 완료 {n_scored:,}개 · {time.time()-t0:.1f}s · 상위 {len(top):,}개 "
          f"(컷오프 예측 pChEMBL {cut:.3f})")

    head = ["rank", "id", "smiles", "pred_pchembl", "known_active", "MW", "cLogP",
            "HBD", "HBA", "TPSA", "RotB", "ro5_violations", "scaffold"]
    n_known_top = 0
    with open(os.path.join(EXP, "stage2_scored_top.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(head)
        for i, (p, cid, rec) in enumerate(top, 1):
            k = int(cid in known)
            n_known_top += k
            w.writerow([i, cid, rec["smiles"], round(p, 3), k, rec["MW"], rec["cLogP"],
                        rec["HBD"], rec["HBA"], rec["TPSA"], rec["RotB"],
                        rec["ro5_violations"], rec["scaffold"]])

    with open(os.path.join(EXP, "stage2_score_histogram.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["bin_low", "bin_high", "n"])
        for lo, hi, n in zip(BINS[:-1], BINS[1:], hist):
            if n:
                w.writerow([round(float(lo), 2), round(float(hi), 2), int(n)])

    with open(os.path.join(EXP, "counts_stage2.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["stage", "n", "note"])
        w.writerow(["1단계 통과", n_in, "stage1_pass.csv 행 수"])
        w.writerow(["지문 생성 성공", n_scored, f"실패 {n_in - n_scored}개"])
        w.writerow(["2단계 상위 선택", len(top),
                    f"예측 pChEMBL >= {cut:.3f}"])
        w.writerow(["상위 중 기학습 분자", n_known_top,
                    "학습에 쓰인 분자가 상위로 올라온 수(농축 확인용)"])
    print(f"상위 {len(top):,}개 중 학습에 쓰였던 분자 {n_known_top:,}개")
    print(f"저장: experiment/stage2_scored_top.csv")


if __name__ == "__main__":
    main()
