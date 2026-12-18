"""1단계: ChEMBL 37 전수(2,897,819개)에 물성 규칙과 구조 경보를 적용한다.

가상 스크리닝은 분자당 계산비용이 낮은 모델부터 적용한다. 이 단계는 RDKit 기술자
계산만 쓰므로 분자당 1 ms 수준이고, 전수 적용이 가능하다.

판정 순서(앞 단계에서 탈락하면 뒤는 계산하지 않는다)
  1 parse_fail      RDKit이 읽지 못하거나 중원자가 없는 구조
  2 mixture         '.'을 포함한 염·혼합물(단일 성분만 남긴다)
  3 bad_element     유기 소분자 원소 집합을 벗어난 구조(금속 착물 등)
  4 duplicate       표준 SMILES가 앞서 나온 것과 같은 구조
  5 ro5_fail        Lipinski 위반 2개 이상
  6 alert           PAINS 구조 경보에 걸린 구조
  7 pass            통과. Bemis-Murcko 골격을 함께 기록한다

구조 경보로 PAINS만 쓰고 Brenk는 쓰지 않는다. check_positive_controls.py 결과,
Brenk는 승인된 CA2 억제제 7개 중 2개(브린졸아미드·아세타졸아미드)를 탈락시킨다.
브린졸아미드는 이 연구의 수용체 구조 4M2R에 결합한 리간드이므로, 이를 제거하는
규칙은 이 표적에 적용할 수 없다. PAINS는 7개를 모두 통과시킨다.

사용법:
    python stage1_filter.py            전수 실행
    python stage1_filter.py --bench N  앞 N개로 속도만 측정
"""
import argparse, csv, io, os, sys, time, zipfile
from collections import Counter
from multiprocessing import Pool, cpu_count

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "data", "chembl_37_id_smiles.zip")
INNER = "chembl_37_id_smiles.txt"
EXP = os.path.join(HERE, "experiment")

ALLOWED = {"H", "B", "C", "N", "O", "F", "Si", "P", "S", "Cl", "Se", "Br", "I"}
CHUNK = 20000

_CAT = None


def _catalog():
    """구조 경보 카탈로그는 무거우므로 워커마다 한 번만 만든다."""
    global _CAT
    if _CAT is None:
        from rdkit.Chem import FilterCatalog
        p = FilterCatalog.FilterCatalogParams()
        for name in ("PAINS_A", "PAINS_B", "PAINS_C"):
            p.AddCatalog(getattr(FilterCatalog.FilterCatalogParams.FilterCatalogs, name))
        _CAT = FilterCatalog.FilterCatalog(p)
    return _CAT


def work(chunk):
    """한 묶음을 판정한다. 중복 제거는 전역 순서가 필요하므로 여기서 하지 않는다."""
    from rdkit import Chem, RDLogger
    from rdkit.Chem import Descriptors as D, Crippen, Lipinski as L
    from rdkit.Chem.Scaffolds import MurckoScaffold as M
    RDLogger.DisableLog("rdApp.*")
    cat = _catalog()
    out = []
    for cid, smi in chunk:
        if "." in smi:
            out.append((cid, smi, "mixture", None, None, None, None, None, None, None, None))
            continue
        m = Chem.MolFromSmiles(smi)
        if m is None or m.GetNumHeavyAtoms() == 0:
            out.append((cid, smi, "parse_fail", None, None, None, None, None, None, None, None))
            continue
        if any(a.GetSymbol() not in ALLOWED for a in m.GetAtoms()):
            out.append((cid, smi, "bad_element", None, None, None, None, None, None, None, None))
            continue
        key = Chem.MolToSmiles(m)
        mw, lp = D.MolWt(m), Crippen.MolLogP(m)
        hbd, hba = L.NumHDonors(m), L.NumHAcceptors(m)
        tpsa, rot = D.TPSA(m), L.NumRotatableBonds(m)
        v = int(mw > 500) + int(lp > 5) + int(hbd > 5) + int(hba > 10)
        if v > 1:
            out.append((cid, key, "ro5_fail", round(mw, 2), round(lp, 2), hbd, hba,
                        round(tpsa, 2), rot, v, None))
            continue
        hit = cat.GetFirstMatch(m)
        if hit is not None:
            out.append((cid, key, "alert:" + hit.GetDescription()[:40], round(mw, 2),
                        round(lp, 2), hbd, hba, round(tpsa, 2), rot, v, None))
            continue
        sc = M.MurckoScaffoldSmiles(mol=m) or "(acyclic)"
        out.append((cid, key, "pass", round(mw, 2), round(lp, 2), hbd, hba,
                    round(tpsa, 2), rot, v, sc))
    return out


def stream(limit=None):
    with zipfile.ZipFile(SRC) as z, z.open(INNER) as f:
        r = csv.reader(io.TextIOWrapper(f, encoding="utf-8"), delimiter="\t")
        next(r)
        buf = []
        n = 0
        for rec in r:
            if len(rec) < 2:
                continue
            buf.append((rec[0], rec[1]))
            n += 1
            if len(buf) >= CHUNK:
                yield buf
                buf = []
            if limit and n >= limit:
                break
        if buf:
            yield buf


HEAD = ["id", "smiles", "status", "MW", "cLogP", "HBD", "HBA", "TPSA", "RotB",
        "ro5_violations", "scaffold"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", type=int, default=0)
    ap.add_argument("--workers", type=int, default=max(1, cpu_count() - 2))
    a = ap.parse_args()
    os.makedirs(EXP, exist_ok=True)

    t0 = time.time()
    counts = Counter()
    seen = set()
    total = 0
    suffix = f"_bench{a.bench}" if a.bench else ""
    pass_path = os.path.join(EXP, f"stage1_pass{suffix}.csv")
    rej_path = os.path.join(EXP, f"stage1_rejected_sample{suffix}.csv")

    fp = open(pass_path, "w", newline="", encoding="utf-8")
    wp = csv.writer(fp)
    wp.writerow(HEAD)
    fr = open(rej_path, "w", newline="", encoding="utf-8")
    wr = csv.writer(fr)
    wr.writerow(HEAD)
    rej_written = 0

    with Pool(a.workers) as pool:
        for res in pool.imap(work, stream(a.bench or None), chunksize=1):
            for row in res:
                total += 1
                st = row[2]
                if st == "pass":
                    if row[1] in seen:
                        counts["duplicate"] += 1
                        continue
                    seen.add(row[1])
                    counts["pass"] += 1
                    wp.writerow(row)
                else:
                    counts[st.split(":")[0]] += 1
                    if st.startswith("alert"):
                        counts["alert_detail:" + st[6:]] += 1
                    # 탈락 근거를 전수 저장하면 파일이 과도하게 커져, 2000개마다 1개를 표본 보관한다
                    if total % 2000 == 0 and rej_written < 3000:
                        wr.writerow(row)
                        rej_written += 1
            if total % 200000 < CHUNK:
                el = time.time() - t0
                print(f"  {total:>9,}개 처리 · {el:6.1f}s · {total/max(el,1e-9):,.0f}개/s",
                      flush=True)
    fp.close()
    fr.close()

    el = time.time() - t0
    print(f"\n총 {total:,}개 · {el:.1f}s · {total/el:,.0f}개/s · 워커 {a.workers}")
    order = ["parse_fail", "mixture", "bad_element", "duplicate", "ro5_fail", "alert", "pass"]
    print(f"{'판정':<14}{'개수':>12}")
    for k in order:
        print(f"{k:<14}{counts[k]:>12,}")
    print(f"{'합계':<14}{sum(counts[k] for k in order):>12,}")

    if not a.bench:
        with open(os.path.join(EXP, "counts_stage1.csv"), "w", newline="",
                  encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["stage", "n", "note"])
            w.writerow(["배포 파일 전체 행", total, "chembl_37_chemreps.txt.gz 유래"])
            run = total
            for k, note in [("parse_fail", "RDKit 해석 실패"), ("mixture", "염·혼합물"),
                            ("bad_element", "허용 원소 밖"), ("duplicate", "표준 SMILES 중복"),
                            ("ro5_fail", "Ro5 위반 2개 이상"), ("alert", "PAINS 경보")]:
                run -= counts[k]
                w.writerow([f"{k} 제외 후", run, f"{note} {counts[k]:,}개 제외"])
            w.writerow(["1단계 통과", counts["pass"], "scaffold 계산 완료"])
        with open(os.path.join(EXP, "stage1_alert_breakdown.csv"), "w", newline="",
                  encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["alert_rule", "n"])
            for k, v in counts.most_common():
                if k.startswith("alert_detail:"):
                    w.writerow([k.split(":", 1)[1], v])
    print(f"\n통과 목록: {pass_path}")


if __name__ == "__main__":
    main()
