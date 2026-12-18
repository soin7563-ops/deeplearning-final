"""ADMET 판정 기준을 승인 약물로 보정한다.

기준을 임의로 정하면 실제 약을 떨어뜨릴 수 있다. 승인된 CA2 억제제와 녹내장
점안약을 모델에 넣어, 어떤 지표가 이들을 통과시키고 어떤 지표가 떨어뜨리는지
직접 측정한 뒤 그 결과로 기준을 정한다.

출력: experiment/admet_threshold_calibration.csv
"""
import csv, os, sys

import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stage5_admet import RULES, PCT, _disable_rich_progress  # noqa: E402

CONTROLS = [
    ("BRINZOLAMIDE", "CHEMBL220491", "CA2 억제제 · 녹내장 점안",
     "CCN[C@H]1CN(CCCOC)S(=O)(=O)c2sc(S(N)(=O)=O)cc21"),
    ("DORZOLAMIDE", "CHEMBL1201162", "CA2 억제제 · 녹내장 점안",
     "CCN[C@H]1C[C@H](C)S(=O)(=O)c2sc(S(N)(=O)=O)cc21"),
    ("ACETAZOLAMIDE", "CHEMBL20", "CA2 억제제 · 경구",
     "CC(=O)Nc1nnc(S(N)(=O)=O)s1"),
    ("METHAZOLAMIDE", "CHEMBL19", "CA2 억제제 · 경구",
     "CC(=O)/N=c1/sc(S(N)(=O)=O)nn1C"),
    ("DICHLORPHENAMIDE", "CHEMBL17", "CA2 억제제 · 경구",
     "NS(=O)(=O)c1cc(Cl)c(Cl)c(S(N)(=O)=O)c1"),
    ("TOPIRAMATE", "CHEMBL220492", "CA2 억제제 · 설파메이트",
     "CC1(C)O[C@@H]2[C@@H](CO[C@@]3(COS(N)(=O)=O)OC(C)(C)O[C@@H]23)O1"),
    ("TIMOLOL", "CHEMBL499", "녹내장 점안 · 베타차단제(다른 기전 대조)",
     "CC(C)(C)NC[C@H](O)COc1nsnc1N1CCOCC1"),
    ("LATANOPROST", "CHEMBL1051", "녹내장 점안 · FP 작용제(다른 기전 대조)",
     "CC(C)OC(=O)CCC/C=C\\C[C@@H]1[C@@H](CC[C@@H](O)CCc2ccccc2)[C@H](O)C[C@@H]1O"),
]


def main():
    _disable_rich_progress()
    from admet_ai import ADMETModel

    model = ADMETModel()
    preds = model.predict(smiles=[s for _, _, _, s in CONTROLS]).reset_index(drop=True)

    rows = []
    for i, (name, cid, role, smi) in enumerate(CONTROLS):
        for ep, thr, kind, why in RULES:
            raw = preds[ep].iloc[i] if ep in preds.columns else None
            pct = preds[ep + PCT].iloc[i] if ep + PCT in preds.columns else None
            verdict = ""
            if kind == "탈락" and thr is not None and pct is not None:
                verdict = "통과" if pct <= thr else "탈락"
            rows.append({
                "drug": name, "chembl_id": cid, "drug_role": role, "endpoint": ep,
                "raw_value": None if raw is None else round(float(raw), 4),
                "approved_percentile": None if pct is None else round(float(pct), 1),
                "rule_role": kind,
                "percentile_max": "" if thr is None else thr,
                "verdict_under_rule": verdict,
                "raw_fail_at_0.5": ("" if raw is None or ep in
                                    ("Caco2_Wang", "Solubility_AqSolDB",
                                     "Lipophilicity_AstraZeneca", "LD50_Zhu")
                                    else int(float(raw) >= 0.5)),
            })

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(EXP, "admet_threshold_calibration.csv"), index=False,
              encoding="utf-8-sig")

    print("=== 승인 약물에 대한 판정 (채택한 백분위 기준) ===")
    hard = df[df.rule_role == "탈락"]
    piv = hard.pivot(index="drug", columns="endpoint", values="approved_percentile")
    print(piv.round(1).to_string())
    failed = hard[hard.verdict_under_rule == "탈락"]
    print(f"\n채택 기준에서 탈락한 승인약: "
          f"{sorted(set(failed.drug)) if len(failed) else '없음'}")

    print("\n=== 참고: 확률 0.5를 기준으로 삼았다면 ===")
    naive = df[(df.endpoint.isin(["hERG", "AMES", "DILI", "Carcinogens_Lagunin",
                                  "ClinTox"])) & (df["raw_fail_at_0.5"] != "")]
    bad = naive[naive["raw_fail_at_0.5"] == 1]
    for d in sorted(set(bad.drug)):
        eps = bad[bad.drug == d]
        print(f"  {d:<18} 탈락 사유: "
              + ", ".join(f"{r.endpoint}={r.raw_value}" for r in eps.itertuples()))
    print(f"  → 승인약 {len(set(bad.drug))}/{len(CONTROLS)}종이 탈락한다")
    print("\n저장: experiment/admet_threshold_calibration.csv")


if __name__ == "__main__":
    main()
