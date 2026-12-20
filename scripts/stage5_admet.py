"""5단계: ADMET-AI로 흡수·대사·독성 지표를 예측한다.

ADMET-AI는 TDC(Therapeutics Data Commons)의 여러 과제를 한 번에 학습한
Chemprop-RDKit 다중과제 모델이다. 분자 하나에 수십 개 지표를 내준다.

판정에 쓰는 지표는 아래 표로 한정하고, 나머지는 참고용으로 파일에만 남긴다.
지표를 고른 이유를 함께 적는다. 모든 지표를 한꺼번에 기준으로 삼으면
어떤 후보도 남지 않거나, 왜 떨어졌는지 설명할 수 없기 때문이다.

판정 기준을 백분위로 잡은 이유
  처음에는 확률 0.5를 임계값으로 썼다. 그런데 승인된 CA2 억제제 4종을 넣어 보니
  3종이 탈락했다(아세타졸아미드 DILI 0.920, 브린졸아미드 AMES 0.663,
  도르졸아미드 AMES 0.605). 실제로 쓰이는 약을 떨어뜨리는 기준은 쓸 수 없다.
  ADMET-AI는 각 지표마다 DrugBank 승인 약물 대비 백분위를 함께 내주므로,
  절대 확률 대신 이 백분위로 판정한다. 근거는
  experiment/admet_threshold_calibration.csv에 있다.

지표를 탈락과 기록으로 나눈 이유
  승인된 CA2 억제제는 AMES 83~90, 발암성 87~98 백분위에 몰려 있다. 이 모델이
  설폰아미드 계열 자체에 높은 값을 주기 때문으로 보인다. 그래서 이 지표들은
  탈락 기준으로 쓰지 않고 표시만 한다. 승인약이 모두 낮은 쪽에 있는 지표
  (hERG 4~51, ClinTox 10~56 백분위)만 탈락 기준으로 쓴다.

투여 경로에 대한 주의
  녹내장 치료제에는 점안제(브린졸아미드·도르졸아미드)와 경구제(아세타졸아미드)가
  모두 있다. 경구 흡수 지표는 점안제에는 그대로 적용되지 않으므로 기록만 한다.

출력(experiment/)
  stage5_admet_full.csv    모든 지표 원본
  stage5_admet_judged.csv  판정에 쓴 지표와 통과 여부
  counts_stage5.csv
  admet_endpoint_selection.csv  지표 선정 근거
"""
import argparse, csv, os, sys, time

import pandas as pd


def _disable_rich_progress():
    """한글 Windows 콘솔(cp949)에서 Lightning의 Rich 진행바가 죽는 문제를 막는다.

    Rich는 레거시 Windows 콘솔 API로 직접 출력해 PYTHONIOENCODING이나 chcp로는
    고쳐지지 않는다. 진행바를 끄면 예측 결과에는 영향이 없다.
    """
    import lightning.pytorch as pl
    original = pl.Trainer.__init__

    def patched(self, *args, **kwargs):
        kwargs["enable_progress_bar"] = False
        kwargs["logger"] = False
        kwargs["enable_model_summary"] = False
        original(self, *args, **kwargs)

    pl.Trainer.__init__ = patched

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")

# 판정은 DrugBank 승인약 대비 백분위(0~100)로 한다.
# (지표, 백분위 상한, 역할, 고른 이유)
#   백분위 상한 = 승인 약물 가운데 이 값보다 나쁜 쪽 상위 몇 %까지 허용할지.
#   역할 "탈락" = 상한을 넘으면 제외 / "기록" = 값만 남긴다.
RULES = [
    ("hERG", 90, "탈락",
     "hERG 통로 억제는 심장 부정맥 위험이다. 승인된 CA2 억제제는 4~51 백분위로 "
     "모두 낮은 쪽에 있어 탈락 기준으로 쓸 수 있다."),
    ("ClinTox", 90, "탈락",
     "임상시험 독성 탈락 예측. 승인약이 10~56 백분위라 탈락 기준으로 쓸 수 있다."),
    ("AMES", None, "기록",
     "세균 돌연변이 예측. 승인된 CA2 억제제가 83~90 백분위에 몰려 있어 "
     "이 지표로 거르면 도르졸아미드도 탈락한다. 표시만 한다."),
    ("DILI", None, "기록",
     "약물 유발 간손상 예측. 아세타졸아미드가 86 백분위라 탈락 기준으로 쓸 수 없다."),
    ("Carcinogens_Lagunin", None, "기록",
     "발암성 예측. 승인약이 87~98 백분위다. 설폰아미드 계열에 치우친 것으로 보여 "
     "표시만 한다."),
    ("LD50_Zhu", None, "기록", "급성 독성 추정. 참고용으로 남긴다."),
    ("CYP3A4_Veith", None, "기록", "약물 상호작용 가능성. 참고용으로 남긴다."),
    ("CYP2D6_Veith", None, "기록", "위와 같다."),
    ("HIA_Hou", None, "기록",
     "사람 장 흡수. 점안제에는 적용되지 않으므로 기록만 한다."),
    ("Caco2_Wang", None, "기록", "세포 투과도. 경로 의존적이라 기록만 한다."),
    ("Solubility_AqSolDB", None, "기록",
     "용해도. 이 연구의 자체 용해도 모델과 비교하는 데 쓴다."),
    ("Lipophilicity_AstraZeneca", None, "기록", "지용성. cLogP와 비교하는 데 쓴다."),
    ("BBB_Martins", None, "기록",
     "혈뇌장벽 투과. 녹내장 표적에는 요구되지 않아 기록만 한다."),
]
PCT = "_drugbank_approved_percentile"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="id,smiles 열을 가진 CSV")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()

    _disable_rich_progress()
    from admet_ai import ADMETModel

    df = pd.read_csv(a.input)
    if a.limit:
        df = df.head(a.limit)
    print(f"ADMET 예측 대상 {len(df):,}개")

    t0 = time.time()
    model = ADMETModel()
    preds = model.predict(smiles=df.smiles.tolist())
    print(f"예측 완료 {time.time()-t0:.1f}s · 지표 {preds.shape[1]}개")

    preds = preds.reset_index(drop=True)
    preds.insert(0, "smiles", df.smiles.values)
    preds.insert(0, "id", df.id.values)
    preds.to_csv(os.path.join(EXP, "stage5_admet_full.csv"), index=False,
                 encoding="utf-8-sig")

    with open(os.path.join(EXP, "admet_endpoint_selection.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["endpoint", "percentile_max", "role", "reason",
                    "raw_in_output", "percentile_in_output"])
        for name, thr, role, why in RULES:
            w.writerow([name, "" if thr is None else thr, role, why,
                        int(name in preds.columns),
                        int(name + PCT in preds.columns)])

    judged = preds[["id", "smiles"]].copy()
    fail_reason = [[] for _ in range(len(preds))]
    missing = []
    for name, thr, role, why in RULES:
        col, pcol = name, name + PCT
        if col in preds.columns:
            judged[col] = preds[col].round(4)
        if pcol in preds.columns:
            judged[pcol] = preds[pcol].round(1)
        if role != "탈락" or thr is None:
            continue
        if pcol not in preds.columns:
            missing.append(pcol)
            continue
        bad = preds[pcol] > thr
        for i in judged.index[bad]:
            fail_reason[i].append(f"{name} 백분위 {preds[pcol].iloc[i]:.0f}>{thr}")
    if missing:
        print(f"  !! 출력에 없는 백분위 지표: {missing} "
              f"(admet_endpoint_selection.csv에 0으로 기록)")

    cal_p = os.path.join(EXP, "solubility_threshold_calibration.csv")
    if os.path.exists(cal_p):
        cal = pd.read_csv(cal_p)
        threshold = float(cal["threshold_logS"].iloc[0])
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from build_final_candidates import predict_solubility
        sol = predict_solubility(judged["smiles"].tolist())
        judged["predicted_logS"] = sol
        judged["solubility_pass"] = [int(v is not None and v >= threshold) for v in sol]
        for i, value in enumerate(sol):
            if value is None or value < threshold:
                fail_reason[i].append(f"solubility logS below {threshold:.3f}")
    judged["fail_reasons"] = ["; ".join(r) for r in fail_reason]
    judged["admet_pass"] = [int(not r) for r in fail_reason]
    judged.to_csv(os.path.join(EXP, "stage5_admet_judged.csv"), index=False,
                  encoding="utf-8-sig")

    n_pass = int(judged.admet_pass.sum())
    with open(os.path.join(EXP, "counts_stage5.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["stage", "n", "note"])
        w.writerow(["ADMET 입력", len(judged), os.path.basename(a.input)])
        if "solubility_pass" in judged.columns:
            cal = pd.read_csv(os.path.join(EXP, "solubility_threshold_calibration.csv"))
            n_used = int(cal["기준 산정에 사용"].sum()) if "기준 산정에 사용" in cal else len(cal)
            w.writerow(["용해도 통과", int(judged["solubility_pass"].sum()),
                        f"예측 logS >= {float(cal['threshold_logS'].iloc[0]):.3f} "
                        f"(CA2 억제제 {n_used}종 중 최솟값 - 모델 시험 MAE)"])
        w.writerow(["ADMET 통과", n_pass,
                    "탈락 기준: " + ", ".join(f"{n} 백분위<={t}" for n, t, r, _ in RULES
                                           if r == "탈락" and t is not None)])
        for name, thr, role, why in RULES:
            pcol = name + PCT
            if role == "탈락" and thr is not None and pcol in preds.columns:
                w.writerow([f"  {name} 백분위 초과", int((preds[pcol] > thr).sum()),
                            "중복 집계"])
    print(f"ADMET 통과 {n_pass:,} / {len(judged):,}")
    print("저장: experiment/stage5_admet_full.csv, stage5_admet_judged.csv")


if __name__ == "__main__":
    main()
