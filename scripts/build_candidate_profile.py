"""최종 후보의 물성 범위를 미리 계산해 파일로 남긴다.

왜 필요한가

  스킬이 "최종 후보의 MW·cLogP·TPSA·logS 범위를 실제 파일에서 계산해
  설명한다"고 시키면, 보고서를 쓰는 모델이 30행짜리 표를 열어 최솟값과
  최댓값을 직접 구해야 한다. 그 산수가 실제로 틀렸다. 1차 생성본은 TPSA
  하한을 46.6이 아니라 50.3(두 번째로 작은 값)으로 적었다.

  계산은 틀릴 수 있고, 읽기는 틀리기 어렵다. 그래서 여기서 계산해 두고
  스킬은 읽기만 시킨다. 비용도 줄어든다. 모델이 원본 표를 열지 않아도 된다.

사용법
    python -I scripts/build_candidate_profile.py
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
OUT = os.path.join(EXP, "final_candidates_profile.csv")

d = pd.read_csv(os.path.join(EXP, "final_candidates.csv"))

rows = []
for col, label, nd in (("MW", "분자량 (MW)", 1),
                       ("cLogP", "지용성 (cLogP)", 2),
                       ("TPSA", "극성 표면적 (TPSA)", 1),
                       ("예측 logS", "예측 용해도 (logS)", 3)):
    v = pd.to_numeric(d[col], errors="coerce").dropna()
    lo, hi = v.min(), v.max()
    rows.append({
        "항목": label,
        "최솟값": f"{lo:.{nd}f}",
        "최댓값": f"{hi:.{nd}f}",
        "중앙값": f"{v.median():.{nd}f}",
        "가장 낮은 분자": d.loc[v.idxmin(), "id"],
        "가장 높은 분자": d.loc[v.idxmax(), "id"],
    })

n = len(d)
sul = int(pd.to_numeric(d["1차 설폰아미드"], errors="coerce").fillna(0).sum())
rows.append({"항목": "1차 설폰아미드 보유", "최솟값": "", "최댓값": "",
             "중앙값": f"{sul}/{n} ({sul / n:.0%})",
             "가장 낮은 분자": "", "가장 높은 분자": ""})
rows.append({"항목": "서로 다른 골격 수", "최솟값": "", "최댓값": "",
             "중앙값": f"{d['scaffold'].nunique()}/{n}",
             "가장 낮은 분자": "", "가장 높은 분자": ""})

out = pd.DataFrame(rows)
out.to_csv(OUT, index=False, encoding="utf-8")

print(f"저장: {os.path.relpath(OUT, HERE)}")
print(out.to_string(index=False))
