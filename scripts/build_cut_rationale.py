"""단계별 컷 크기를 측정된 계산비용으로 설명한다."""
import os
import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")
budget = pd.read_csv(os.path.join(EXP, "compute_budget.csv"), encoding="utf-8-sig")
budget = budget[budget["구분"] == "선별"]
stages = ["3단계 골격 다양화", "4단계 재채점", "5단계 ADMET", "6단계 도킹"]
labels = ["2단계 상위 선택", "3단계 골격 선택", "4단계 상위 선택", "도킹 대상"]
cuts = [50000, 20000, 2000, 300]
rows = []
for label, n, stage in zip(labels, cuts, stages):
    row = budget[budget["단계"] == stage].iloc[0]
    per = float(row["분자 하나당 코어·초"])
    total = n * per
    rows.append({"단계": label, "컷 크기": n, "다음 단계": stage,
                 "다음 단계 분자당 비용(코어·초)": per,
                 "예상 코어·초": round(total, 2),
                 "예상 코어·시간": round(total / 3600, 4),
                 "근거": f"실측 분자당 비용 {per:g} 코어·초 × {n:,}개로 계산"})
out = pd.DataFrame(rows)
out.to_csv(os.path.join(EXP, "stage_cut_rationale.csv"), index=False, encoding="utf-8-sig")
print(out.to_string(index=False))
