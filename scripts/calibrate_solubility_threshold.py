"""용해도 하한을 승인된 약으로 정한다.

왜 이렇게 하는가

이 연구는 판정 기준을 임의로 정하지 않는다. 승인된 약을 먼저 통과시켜 보고,
그 약들이 다 통과하는 선에서 기준을 잡는다. Brenk 필터를 버린 것도, ADMET
확률 0.5를 버린 것도 같은 방식으로 판단했다.

누구를 기준으로 삼을 것인가

승인된 녹내장 약이라고 다 같지 않다. 우리가 거르려는 것은 CA2를 막는
설폰아미드 계열이다. 작용 방식도 화학 구조도 다른 약을 기준에 넣으면,
그 약 하나 때문에 기준이 엉뚱한 데로 끌려간다.

실제로 그런 일이 있었다. 라타노프로스트는 예측 logS가 -6.218인데, CA2
억제제 6종은 -1.66에서 -3.18 사이다. 라타노프로스트를 넣으면 기준이 3 log
낮아져 거의 아무것도 거르지 못한다. 라타노프로스트는 CA2 억제제가 아니라
프로스타글란딘 유사체이고, 각막을 통과시키려고 일부러 기름에 잘 녹게 만든
에스터 프로드러그다. 물에 녹는 정도를 따지는 기준으로 삼기에 알맞지 않다.

그래서 **CA2를 막는 약만** 기준으로 쓴다. 뺀 약과 뺀 이유는 결과 파일에
그대로 남긴다.

여유를 얼마나 둘 것인가

예측에는 오차가 있다. 이 용해도 모델의 시험 평균절대오차는
`model_solubility_metrics.csv`에 있다. 가장 안 녹는 CA2 억제제의 예측값에서
그 오차만큼 더 내려 기준을 잡는다. 그래야 예측이 조금 빗나간 진짜 후보를
잃지 않는다.

    기준 = (CA2 억제제 중 예측 logS 최솟값) - (시험 MAE)
"""
import os
import sys

import pandas as pd

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from calibrate_admet_thresholds import CONTROLS          # noqa: E402
from build_final_candidates import predict_solubility    # noqa: E402

# 기준을 정하는 데 쓰지 않을 약과 그 이유.
# 녹내장 약이지만 CA2를 막는 약이 아니라서 뺀다.
EXCLUDED = {
    "LATANOPROST": "CA2 억제제가 아니다. 프로스타글란딘 F2α 유사체이며, 각막 투과를 "
                   "위해 일부러 친유성으로 만든 에스터 프로드러그다. 물에 녹는 정도를 "
                   "따지는 기준으로 삼으면 기준이 3 log 낮아져 거의 거르지 못한다",
    "TIMOLOL": "CA2 억제제가 아니다. 베타 차단제로 작용 방식과 화학 구조가 다르다",
}


def test_mae():
    """용해도 모델의 시험 평균절대오차를 읽는다. 실제로 쓴 모델의 값을 쓴다."""
    m = pd.read_csv(os.path.join(EXP, "model_solubility_metrics.csv"))
    row = m[(m.split == "test") & (m.model.str.contains("MLP"))]
    if row.empty:
        raise SystemExit("용해도 모델의 시험 성능을 찾지 못했다")
    return float(row.MAE.iloc[0])


def main():
    vals = predict_solubility([c[3] for c in CONTROLS])
    if any(v is None for v in vals):
        raise SystemExit("일부 승인약의 용해도를 예측하지 못했다")

    rows = []
    for (name, cid, role, _smi), v in zip(CONTROLS, vals):
        used = name not in EXCLUDED
        rows.append({
            "drug": name,
            "chembl_id": cid,
            "role": role,
            "predicted_logS": round(float(v), 3),
            "기준 산정에 사용": int(used),
            "제외 사유": "" if used else EXCLUDED[name],
        })

    used_vals = [r["predicted_logS"] for r in rows if r["기준 산정에 사용"]]
    worst = min(used_vals)
    mae = test_mae()
    threshold = round(worst - mae, 3)

    for r in rows:
        r["threshold_logS"] = threshold
        r["pass"] = int(r["predicted_logS"] >= threshold)

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(EXP, "solubility_threshold_calibration.csv"),
              index=False, encoding="utf-8-sig")

    print("=== 승인약 예측 용해도 ===")
    print(df[["drug", "role", "predicted_logS", "기준 산정에 사용", "pass"]]
          .to_string(index=False))
    print()
    print(f"기준 산정에 쓴 약 {len(used_vals)}종 중 가장 안 녹는 값 : {worst:.3f}")
    print(f"용해도 모델 시험 MAE                      : {mae:.3f}")
    print(f"기준 = {worst:.3f} - {mae:.3f}            = {threshold:.3f}")
    print()
    # 통과해야 하는 것은 기준을 정하는 데 쓴 약들이다. 일부러 뺀 약은
    # 다른 계열이므로 떨어질 수 있고, 떨어진다면 그 사실을 적어 둔다.
    used = df[df["기준 산정에 사용"] == 1]
    other = df[df["기준 산정에 사용"] == 0]
    n_used_pass = int(used["pass"].sum())
    print(f"기준 산정에 쓴 CA2 억제제 {len(used)}종 중 통과 {n_used_pass}종"
          + ("" if n_used_pass == len(used) else "  !! 전부 통과해야 한다"))

    failed_other = other[other["pass"] == 0]
    if len(failed_other):
        print()
        print("다른 기전 대조약 중 이 기준에 걸리는 것:")
        for _, r in failed_other.iterrows():
            print(f"  {r['drug']} (logS {r['predicted_logS']})")
        print("  이 기준은 CA2 설폰아미드 계열에 맞춘 것이다. 다른 계열 약까지")
        print("  통과시키도록 느슨하게 잡으면 아무것도 거르지 못한다.")
        print("  한계로 보고서에 적는다.")

    print("\n저장: experiment/solubility_threshold_calibration.csv")
    return 0 if n_used_pass == len(used) else 1


if __name__ == "__main__":
    sys.exit(main())
