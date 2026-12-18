"""깔때기가 실제로 활성 분자를 위로 올리는지 검증한다.

왜 따로 검증하는가
  단계별로 수가 줄어드는 것만으로는 "잘 걸렀다"고 말할 수 없다. 아무 기준으로나
  줄여도 숫자는 줄어든다. 걸러낸 결과가 쓸모 있으려면, 실제로 CA2에 붙는다고
  알려진 분자가 위로 올라와야 한다.

  주의할 점이 있다. 알려진 활성 분자 8,403개 가운데 5,861개는 모델 학습에 썼다.
  이들이 위로 올라오는 것은 당연하므로 성능 근거가 될 수 없다. 그래서 학습에
  쓰지 않은 시험 집합 1,255개만으로 따로 계산한다. 이 수치가 진짜 성능이다.

  두 모델이 서로 얼마나 다르게 보는지도 여기서 공정하게 잰다. 4단계에서 잰
  상관은 이미 LightGBM 상위로 걸러진 집합에서 잰 것이라 실제보다 낮게 나온다.
  시험 집합에서는 그런 치우침이 없다.

출력(experiment/)
  enrichment_validation.csv   집합별 활성 분자 농축 정도
  model_agreement.csv         두 모델의 일치도 (치우치지 않은 비교 포함)
"""
import csv, os

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP, DATA = os.path.join(HERE, "experiment"), os.path.join(HERE, "data")


def ids_of(fname):
    p = os.path.join(DATA, fname)
    if not os.path.exists(p):
        return set()
    d = pd.read_csv(p)
    col = "chembl_id" if "chembl_id" in d.columns else d.columns[0]
    return set(d[col].astype(str))


def main():
    train = ids_of("ca2_train.csv")
    valid = ids_of("ca2_valid.csv")
    test = ids_of("ca2_test.csv")
    held = test | valid
    print(f"알려진 활성 분자 · 학습 {len(train):,} · 검증 {len(valid):,} · "
          f"시험 {len(test):,}")

    lib_total = 2_897_819
    stages = []

    s1 = os.path.join(EXP, "stage1_pass.csv")
    if os.path.exists(s1):
        got = set()
        n1 = 0
        for chunk in pd.read_csv(s1, usecols=["id"], chunksize=500_000):
            n1 += len(chunk)
            got |= set(chunk.id.astype(str)) & (train | valid | test)
        stages.append(("1단계 통과", n1, got))
        print(f"1단계 통과 {n1:,}개 안에 알려진 활성 {len(got):,}개")

    for fname, label in (("stage2_scored_top.csv", "2단계 활성 예측 상위"),
                         ("stage3_diverse.csv", "3단계 골격 다양화"),
                         ("stage4_rescored.csv", "4단계 합의 순위 상위")):
        p = os.path.join(EXP, fname)
        if not os.path.exists(p):
            continue
        d = pd.read_csv(p, usecols=lambda c: c in ("id",))
        ids = set(d.id.astype(str))
        stages.append((label, len(d), ids & (train | valid | test)))

    base_held = None
    rows = []
    for label, n, hits in stages:
        n_train = len(hits & train)
        n_held = len(hits & held)
        rate_held = n_held / n if n else 0.0
        if base_held is None:
            base_held = len(held) / lib_total
        rows.append({
            "집합": label,
            "분자 수": n,
            "알려진 활성(전체)": len(hits),
            "그중 학습에 쓴 것": n_train,
            "그중 학습에 안 쓴 것": n_held,
            "학습에 안 쓴 활성의 비율(%)": round(rate_held * 100, 4),
            "농축 배수": round(rate_held / base_held, 2) if base_held else "",
            "비고": ("학습에 쓴 분자가 위로 오는 것은 성능 근거가 아니다. "
                   "'학습에 안 쓴 것' 열만 성능으로 읽어야 한다."),
        })

    rows.insert(0, {
        "집합": "ChEMBL 전체(기준)",
        "분자 수": lib_total,
        "알려진 활성(전체)": len(train | valid | test),
        "그중 학습에 쓴 것": len(train),
        "그중 학습에 안 쓴 것": len(held),
        "학습에 안 쓴 활성의 비율(%)": round(len(held) / lib_total * 100, 4),
        "농축 배수": 1.0,
        "비고": "아무것도 거르지 않았을 때의 비율",
    })

    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(EXP, "enrichment_validation.csv"), index=False,
               encoding="utf-8-sig")
    print("\n=== 농축 검증 (학습에 쓰지 않은 활성 분자 기준) ===")
    print(out[["집합", "분자 수", "그중 학습에 안 쓴 것",
               "학습에 안 쓴 활성의 비율(%)", "농축 배수"]].to_string(index=False))

    # --- 두 모델의 치우치지 않은 일치도 -------------------------------------
    agree = []
    a = os.path.join(EXP, "model_lgbm_test_pred.csv")
    b = os.path.join(EXP, "model_chemprop_test_pred.csv")
    if os.path.exists(a) and os.path.exists(b):
        da = pd.read_csv(a)[["smiles", "pred_pchembl"]].rename(
            columns={"pred_pchembl": "lgbm"})
        db = pd.read_csv(b)[["smiles", "pred_pchembl"]].rename(
            columns={"pred_pchembl": "chemprop"})
        m = da.merge(db, on="smiles").drop_duplicates("smiles")
        agree.append({
            "비교": "LightGBM vs Chemprop · 시험 집합(치우침 없음)",
            "n": len(m),
            "Spearman": round(float(spearmanr(m.lgbm, m.chemprop).statistic), 4),
            "Pearson": round(float(np.corrcoef(m.lgbm, m.chemprop)[0, 1]), 4),
            "해석": "활성 범위가 넓은 집합에서 잰 값. 두 모델의 실제 일치도다.",
        })
    s4 = os.path.join(EXP, "stage4_all_rescored.csv")
    if os.path.exists(s4):
        d = pd.read_csv(s4)
        agree.append({
            "비교": "LightGBM vs Chemprop · 4단계 후보(상위만 추린 집합)",
            "n": len(d),
            "Spearman": round(float(spearmanr(d.pred_pchembl,
                                              d.pred_chemprop).statistic), 4),
            "Pearson": round(float(np.corrcoef(d.pred_pchembl,
                                               d.pred_chemprop)[0, 1]), 4),
            "해석": ("이미 LightGBM 점수 상위로 걸러진 집합이라 점수 폭이 좁다. "
                   "그래서 상관이 실제보다 낮게 나온다. 후보를 고르는 단계에서 "
                   "두 모델이 실제로 얼마나 다르게 보는지를 보여 준다."),
        })
    if agree:
        pd.DataFrame(agree).to_csv(os.path.join(EXP, "model_agreement.csv"),
                                   index=False, encoding="utf-8-sig")
        print("\n=== 두 모델의 일치도 ===")
        for r in agree:
            print(f"  {r['비교']}\n    Spearman {r['Spearman']} (n={r['n']:,})")
    print("\n저장: experiment/enrichment_validation.csv, model_agreement.csv")


if __name__ == "__main__":
    main()
