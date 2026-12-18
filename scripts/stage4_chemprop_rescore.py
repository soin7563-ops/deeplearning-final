"""4단계: 그래프 신경망으로 다시 채점하고, 두 모델의 합의로 추린다.

왜 합의를 쓰는가
  같은 골격 분할에서 두 모델의 성능은 사실상 같았다(LightGBM MAE 0.710,
  Chemprop 0.725). 어느 한쪽이 더 낫다고 볼 근거가 없으므로 한쪽만 믿지 않는다.
  분자를 보는 방식이 서로 다르기 때문에(한쪽은 지문, 한쪽은 원자-결합 그래프),
  둘 다 높게 본 분자는 한 모델의 버릇 때문에 올라온 것일 가능성이 낮다.
  그래서 두 모델의 순위를 각각 매긴 뒤 평균 순위로 다시 세운다.

  두 모델이 얼마나 다르게 보는지도 함께 기록한다. 둘이 완전히 같게 본다면
  합의는 의미가 없고, 너무 다르게 본다면 둘 다 믿기 어렵다는 뜻이다.

출력(experiment/)
  model_chemprop_metrics.csv   그래프 신경망의 시험 성능
  model_chemprop_test_pred.csv 시험 집합 예측값
  model_agreement.csv          두 모델이 후보를 얼마나 같게 보는지
  stage4_rescored.csv          합의 순위 상위 후보
  counts_stage4.csv            단계별 개수
"""
import argparse, csv, os, subprocess, sys, time

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")
DATA = os.path.join(HERE, "data")
MODELS = os.path.join(HERE, "models")
def _chemprop_exe():
    """Chemprop 실행파일을 찾는다. 경로를 박아 두면 다른 PC에서 못 쓴다.

    Chemprop은 RDKit 버전을 바꿔 버려 별도 환경(vsgnn)에 설치했다. 그래서
    지금 돌고 있는 파이썬과 다른 곳에 있다. 환경 변수로 지정할 수 있게 한다.
    """
    import shutil
    v = os.environ.get("CHEMPROP_EXE")
    if v and os.path.exists(v):
        return v
    found = shutil.which("chemprop")
    if found:
        return found
    # 같은 conda 폴더 안의 이웃 환경을 찾아본다.
    # sys.executable = ...\envs\vscreen\python.exe 이므로 두 번 올라가면 envs다.
    envs = os.path.dirname(os.path.dirname(sys.executable))
    for name in ("vsgnn", "chemprop"):
        for sub in ("Scripts/chemprop.exe", "bin/chemprop"):
            p = os.path.normpath(os.path.join(envs, name, sub))
            if os.path.exists(p):
                return p
    return "chemprop"


CHEMPROP_EXE = _chemprop_exe()
CKPT = os.path.join(MODELS, "chemprop", "model_0", "best.pt")


def metrics(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    err = p - y
    ss = ((y - y.mean()) ** 2).sum()
    return {
        "n": len(y),
        "MAE": round(float(np.abs(err).mean()), 4),
        "RMSE": round(float(np.sqrt((err ** 2).mean())), 4),
        "R2": round(float(1 - (err ** 2).sum() / ss), 4),
        "Spearman": round(float(spearmanr(y, p).statistic), 4),
    }


def save_test_metrics():
    """학습 때 남긴 시험 집합 예측을 읽어 지표를 다시 계산한다."""
    src = os.path.join(MODELS, "chemprop", "model_0", "test_predictions.csv")
    if not os.path.exists(src):
        print(f"  !! {src} 없음 — 성능 지표를 건너뛴다")
        return
    d = pd.read_csv(src)
    tgt = [c for c in d.columns if c != "smiles"]
    pred_col = next((c for c in tgt if "pred" in c.lower()), tgt[-1])
    # chemprop은 예측 열에 목표 열과 같은 이름을 쓴다. 합치기 전에 이름을 바꾼다.
    truth = pd.read_csv(os.path.join(DATA, "ca2_test.csv"))
    m = (d[["smiles", pred_col]].rename(columns={pred_col: "pred_pchembl"})
         .merge(truth[["smiles", "pchembl"]], on="smiles", how="inner"))
    if m.empty:
        print("  !! 시험 집합과 맞출 수 없었다 — 지표 생략")
        return
    row = metrics(m.pchembl, m.pred_pchembl)
    row["split"] = "test"
    row["model"] = "Chemprop D-MPNN"
    pd.DataFrame([row])[["model", "split", "n", "MAE", "RMSE", "R2", "Spearman"]] \
        .to_csv(os.path.join(EXP, "model_chemprop_metrics.csv"), index=False,
                encoding="utf-8-sig")
    m.to_csv(os.path.join(EXP, "model_chemprop_test_pred.csv"), index=False,
             encoding="utf-8-sig")
    print(f"  시험 성능 MAE {row['MAE']} · R2 {row['R2']} · n {row['n']}")


def run_predict(inp, out):
    """예측이 이미 있으면 다시 돌리지 않는다. 다만 입력이 바뀌었으면 돌린다.

    입력이 바뀌었는데도 옛 예측을 쓰면 새로 들어온 분자에 값이 없어 조용히
    빠진다. 입력 파일이 결과보다 나중에 고쳐졌는지로 판단한다.
    """
    if os.path.exists(out):
        if os.path.getmtime(inp) <= os.path.getmtime(out):
            print(f"  이미 있음, 다시 쓰지 않는다: {os.path.basename(out)}")
            return
        print("  입력이 바뀌었다. 예측을 다시 한다.")
        os.remove(out)
    cmd = [CHEMPROP_EXE, "predict", "--test-path", inp,
           "--model-path", CKPT, "--preds-path", out,
           "--smiles-columns", "smiles", "--accelerator", "cpu",
           "--num-workers", "0", "--batch-size", "128"]
    print("  " + " ".join(os.path.basename(c) if os.sep in c else c for c in cmd))
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode != 0:
        sys.stderr.write(r.stdout[-3000:] + "\n" + r.stderr[-3000:] + "\n")
        raise SystemExit(f"chemprop predict 실패 (코드 {r.returncode})")
    print(f"  예측 완료 {time.time() - t0:.1f}s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", type=int, default=2000,
                    help="합의 순위 상위 몇 개를 다음 단계로 보낼지")
    a = ap.parse_args()

    print("=== 4단계: 그래프 신경망 재채점 ===")
    save_test_metrics()

    inp = os.path.join(DATA, "stage3_for_chemprop.csv")
    out = os.path.join(DATA, "stage4_chemprop_preds.csv")
    run_predict(inp, out)

    cand = pd.read_csv(os.path.join(EXP, "stage3_diverse.csv"))
    pr = pd.read_csv(out)
    pcol = next(c for c in pr.columns if c != "smiles" and c != "id")
    pr = pr[["smiles", pcol]].rename(columns={pcol: "pred_chemprop"})
    pr = pr.drop_duplicates("smiles")
    d = cand.merge(pr, on="smiles", how="left")
    miss = int(d.pred_chemprop.isna().sum())
    if miss:
        print(f"  !! 예측값이 없는 분자 {miss}개. 합의에서 제외하고 기록한다")
        d.loc[d.pred_chemprop.isna(), "note"] = "chemprop 예측 실패"
    d = d.dropna(subset=["pred_chemprop"]).copy()

    rho = spearmanr(d.pred_pchembl, d.pred_chemprop).statistic
    agree = pd.DataFrame([{
        "비교": "LightGBM vs Chemprop (4단계 후보)",
        "n": len(d),
        "Spearman": round(float(rho), 4),
        "Pearson": round(float(np.corrcoef(d.pred_pchembl, d.pred_chemprop)[0, 1]), 4),
        "평균차이": round(float((d.pred_chemprop - d.pred_pchembl).mean()), 4),
        "해석": ("두 모델이 후보 순위를 비슷하게 보지만 똑같지는 않다. "
               "그래서 합의 순위가 한쪽만 쓰는 것과 다른 결과를 낸다."),
    }])
    agree.to_csv(os.path.join(EXP, "model_agreement.csv"), index=False,
                 encoding="utf-8-sig")
    print(f"  두 모델 순위 상관 Spearman {rho:.3f} (n={len(d):,})")

    d["rank_lgbm"] = d.pred_pchembl.rank(ascending=False, method="average")
    d["rank_chemprop"] = d.pred_chemprop.rank(ascending=False, method="average")
    d["rank_consensus"] = (d.rank_lgbm + d.rank_chemprop) / 2
    # 평균 순위가 같은 분자가 생길 수 있다. ID로 갈라 늘 같은 순서가 되게 한다.
    d = d.sort_values(["rank_consensus", "id"]).reset_index(drop=True)
    top = d.head(a.keep).copy()

    cols = [c for c in ("id", "smiles", "scaffold", "known_active", "pred_pchembl",
                        "pred_chemprop", "rank_lgbm", "rank_chemprop",
                        "rank_consensus") if c in top.columns]
    top[cols].to_csv(os.path.join(EXP, "stage4_rescored.csv"), index=False,
                     encoding="utf-8-sig")
    d[cols].to_csv(os.path.join(EXP, "stage4_all_rescored.csv"), index=False,
                   encoding="utf-8-sig")

    only_lgbm = set(d.head(a.keep).id) - set(d.sort_values("rank_lgbm").head(a.keep).id)
    n_known = int(top.known_active.sum()) if "known_active" in top else 0
    with open(os.path.join(EXP, "counts_stage4.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["stage", "n", "note"])
        w.writerow(["4단계 입력", len(cand), "stage3_diverse.csv"])
        w.writerow(["그래프 신경망 예측 성공", len(d),
                    f"실패 {miss}개는 제외하고 기록"])
        w.writerow(["4단계 상위 선택", len(top),
                    f"두 모델 평균 순위 상위 {a.keep}개"])
        w.writerow(["  그중 기학습 활성 분자", n_known, "농축 검증용 표시"])
        w.writerow(["  LightGBM 단독 순위에는 없던 분자", len(only_lgbm),
                    "합의를 쓴 효과"])
    print(f"  상위 {len(top):,}개 선택 · 기학습 활성 {n_known}개 포함")
    print(f"  합의 때문에 새로 들어온 분자 {len(only_lgbm):,}개")
    print("저장: experiment/stage4_rescored.csv, counts_stage4.csv")


if __name__ == "__main__":
    main()
