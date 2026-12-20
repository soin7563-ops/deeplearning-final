"""최종 후보를 고르고, 왜 그 분자인지 설명할 수 있게 자료를 모은다.

고르는 방법
  ADMET를 통과한 분자 가운데 두 활성 모델의 합의 순위가 높은 것부터 고른다.
  단, 이미 CA2 억제제로 알려진 분자는 뺀다. 이미 알려진 것을 다시 찾는 것은
  이 연구의 목적이 아니기 때문이다. 다만 몇 개가 올라왔는지는 기록한다.
  같은 골격이 몰리지 않도록 골격당 하나씩만 남긴다.

도킹 점수를 쓰지 않은 이유
  재도킹 검증에 실패했다(RMSD 3.38 A, 기준 2.0 A). 그래서 도킹 점수는
  후보를 거르거나 순위를 매기는 데 쓰지 않고, 참고 값으로만 붙인다.

출력(experiment/)
  final_candidates.csv  최종 후보와 근거가 되는 모든 예측값
  counts_final.csv      최종 개수
"""
import argparse, csv, os, sys

import numpy as np
import pandas as pd
from rdkit import Chem, RDLogger
from rdkit.Chem import Crippen, Descriptors, Lipinski

RDLogger.DisableLog("rdApp.*")

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP, MODELS = os.path.join(HERE, "experiment"), os.path.join(HERE, "models")


# 용해도 모델이 학습 때 쓴 기술자 6개. train_solubility.py의 FEATS와 같아야 한다.
# 그 스크립트를 import하면 학습이 다시 돌아 버리므로 여기에 적고,
# solubility_spec.json에 적힌 이름과 맞는지 확인한다.
SOL_FEATS = [("MW", Descriptors.MolWt), ("cLogP", Crippen.MolLogP),
             ("HBD", Lipinski.NumHDonors), ("HBA", Lipinski.NumHAcceptors),
             ("TPSA", Descriptors.TPSA), ("RotB", Lipinski.NumRotatableBonds)]


def predict_solubility(smiles):
    """최종 후보의 물성을 적기 위해 용해도 모델을 쓴다."""
    import json, pickle
    spec_p = os.path.join(MODELS, "solubility_spec.json")
    if not os.path.exists(spec_p):
        print("  용해도 모델 규격 파일이 없다 — 예측을 건너뛴다")
        return [None] * len(smiles)
    with open(spec_p, encoding="utf-8") as f:
        spec = json.load(f)
    if spec.get("features") != [n for n, _ in SOL_FEATS]:
        print(f"  !! 기술자 목록이 학습 때와 다르다: {spec.get('features')} "
              f"— 예측을 건너뛴다")
        return [None] * len(smiles)

    chosen = spec.get("chosen", "")
    try:
        if "MLP" in chosen:
            with open(os.path.join(MODELS, "solubility_mlp.pkl"), "rb") as f:
                model = pickle.load(f)  # StandardScaler를 품은 파이프라인
        else:
            import lightgbm as lgb
            model = lgb.Booster(model_file=os.path.join(MODELS,
                                                        "solubility_lgbm.txt"))
    except Exception as e:
        print(f"  용해도 모델을 불러오지 못했다: {e}")
        return [None] * len(smiles)

    try:
        X = np.array([[fn(Chem.MolFromSmiles(s)) for _, fn in SOL_FEATS]
                      for s in smiles], dtype=np.float64)
        return np.round(model.predict(X), 3).tolist()
    except Exception as e:
        print(f"  용해도 예측에 실패했다: {e}")
        return [None] * len(smiles)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", type=int, default=30)
    a = ap.parse_args()

    adm = pd.read_csv(os.path.join(EXP, "stage5_admet_judged.csv"))
    s4 = pd.read_csv(os.path.join(EXP, "stage4_rescored.csv"))
    d = s4.merge(adm.drop(columns=["smiles"]), on="id", how="inner")
    n_in = len(d)
    n_admet_pass = int(d.admet_pass.sum())
    d = d[d.admet_pass == 1].copy()

    n_known = int(d.known_active.sum())
    d = d[d.known_active == 0].copy()
    print(f"4단계 후보 {n_in:,} → ADMET 통과 {n_admet_pass:,} → "
          f"이미 알려진 활성 {n_known:,}개 제외 → {len(d):,}개")

    # 순위가 같을 때 ID로 갈라야 골격당 대표가 늘 같은 분자로 뽑힌다.
    d = d.sort_values(["rank_consensus", "id"])
    d = d.drop_duplicates("scaffold", keep="first")
    print(f"골격당 하나만 남겨 {len(d):,}개")

    # 마지막 컷(이 수 -> --keep)은 계산 비용이 아니라 보고 가능한 규모로 정한
    # 것이다. 그런 컷일수록 잘린 쪽을 보여 줘야 근거를 검증할 수 있다.
    short = d.reset_index(drop=True).copy()
    short.insert(0, "순위", range(1, len(short) + 1))
    short["최종 후보에 포함"] = (short["순위"] <= a.keep).astype(int)
    scols = [c for c in ["순위", "id", "smiles", "scaffold", "pred_pchembl",
                         "pred_chemprop", "rank_consensus", "최종 후보에 포함"]
             if c in short.columns]
    short[scols].to_csv(os.path.join(EXP, "final_shortlist.csv"), index=False,
                        encoding="utf-8-sig")
    print(f"컷 앞뒤를 모두 담은 목록 {len(short):,}개 → experiment/final_shortlist.csv")

    top = d.head(a.keep).copy().reset_index(drop=True)

    dock_p = os.path.join(EXP, "docking_results.csv")
    if os.path.exists(dock_p):
        dk = pd.read_csv(dock_p)[["id", "vina_score", "status"]]
        dk = dk.rename(columns={"vina_score": "도킹 점수(참고용)",
                                "status": "도킹 상태"})
        top = top.merge(dk, on="id", how="left")
        got = int(top["도킹 점수(참고용)"].notna().sum())
        print(f"도킹 점수를 붙인 후보 {got}/{len(top)}개 (참고용. 거르는 데 쓰지 않음)")
    else:
        top["도킹 점수(참고용)"] = None
        top["도킹 상태"] = "아직 계산하지 않음"

    props = []
    for s in top.smiles:
        m = Chem.MolFromSmiles(s)
        props.append({
            "MW": round(Descriptors.MolWt(m), 1),
            "cLogP": round(Crippen.MolLogP(m), 2),
            "HBD": Lipinski.NumHDonors(m),
            "HBA": Lipinski.NumHAcceptors(m),
            "TPSA": round(Descriptors.TPSA(m), 1),
            "RotB": Lipinski.NumRotatableBonds(m),
            "1차 설폰아미드": int(m.HasSubstructMatch(
                Chem.MolFromSmarts("[SX4](=O)(=O)[NX3;H2,H1]"))),
        })
    top = pd.concat([top, pd.DataFrame(props)], axis=1)
    top["예측 logS"] = predict_solubility(top.smiles.tolist())
    top.insert(0, "순위", range(1, len(top) + 1))

    cols = ["순위", "id", "smiles", "scaffold", "pred_pchembl", "pred_chemprop",
            "rank_consensus", "MW", "cLogP", "HBD", "HBA", "TPSA", "RotB",
            "1차 설폰아미드", "예측 logS", "hERG_drugbank_approved_percentile",
            "ClinTox_drugbank_approved_percentile", "AMES", "DILI",
            "도킹 점수(참고용)", "도킹 상태"]
    cols = [c for c in cols if c in top.columns]
    top[cols].to_csv(os.path.join(EXP, "final_candidates.csv"), index=False,
                     encoding="utf-8-sig")

    n_sulf = int(top["1차 설폰아미드"].sum())
    with open(os.path.join(EXP, "counts_final.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["stage", "n", "note"])
        w.writerow(["ADMET 통과", n_admet_pass, "5단계 결과"])
        w.writerow(["이미 알려진 활성 분자 제외", n_admet_pass - n_known,
                    f"제외 {n_known}개. 새 후보가 아니므로 뺐다"])
        w.writerow(["골격당 하나만 남김", len(d), "구조 다양성 확보"])
        w.writerow(["최종 후보", len(top), f"합의 순위 상위 {a.keep}개"])
        w.writerow(["  1차 설폰아미드 보유", n_sulf,
                    "아연 결합기. 강한 활성의 95.3%가 가진 구조"])
    print(f"\n최종 후보 {len(top)}개 · 1차 설폰아미드 보유 {n_sulf}개")
    print(top[["순위", "id", "pred_pchembl", "pred_chemprop", "MW", "cLogP",
               "1차 설폰아미드"]].head(10).to_string(index=False))
    print("\n저장: experiment/final_candidates.csv, counts_final.csv")


if __name__ == "__main__":
    main()
