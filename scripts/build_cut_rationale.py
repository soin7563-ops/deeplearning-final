"""단계마다 몇 개를 남길지 어떻게 정했는지, 측정값으로 설명한다.

컷 크기는 임의로 고를 수 있는 숫자다. 그래서 근거를 대야 한다.
그런데 "50,000개 × 비용 = 3 코어·초"처럼 곱셈을 적는 것은 근거가 아니다.
그건 왜 50,000인지에 답하지 않는다.

실제로 컷을 정하는 것은 두 가지다.

1. 계산 예산. 다음 단계가 비싸면 적게 넘겨야 한다. 다만 이 연구에서 예산에
   실제로 묶인 것은 도킹뿐이다. 3~5단계는 2만 개를 넘겨도 1분이 안 걸린다.
   그러니 2~4단계의 컷을 "예산 때문"이라고 말하면 거짓이다.

2. 정밀도와 재현율의 맞바꿈. 적게 남길수록 남은 것 중 진짜 활성의 비율은
   올라가지만(농축), 놓치는 활성 분자도 늘어난다. 2~4단계의 컷은 이쪽이다.

그래서 이 표는 컷마다 **무엇을 얻고 무엇을 잃었는지**를 같이 적는다.
숫자는 enrichment_validation.csv와 compute_budget.csv에서 읽는다.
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

# (컷 이름, 남긴 수, 다음 단계 이름, 농축표에서 찾을 집합 이름, 컷을 정한 성격)
CUTS = [
    ("2단계 상위 선택", 50000, "3단계 골격 다양화", "2단계 활성 예측 상위", "맞바꿈"),
    ("3단계 골격 선택", 20000, "4단계 재채점", "3단계 골격 다양화", "맞바꿈"),
    ("4단계 상위 선택", 2000, "5단계 ADMET", "4단계 합의 순위 상위", "맞바꿈"),
    ("도킹 대상 선택", 300, "6단계 도킹", None, "계산 예산"),
    # 마지막 컷에는 다음 단계가 없다. 그래서 계산 예산으로도, 농축으로도
    # 설명되지 않는다. 설명할 수 없는 컷을 설명한 척하지 않고, 무엇으로
    # 정했는지 그대로 적는다.
    ("최종 후보 선택", None, None, None, "보고 규모"),
]

# 계산 예산에 묶였다고 말하려면 기준이 있어야 한다. 이 PC에서 한 단계에
# 한 시간을 넘기지 않는 것을 기준으로 삼았다.
BUDGET_CORE_HOURS = 6.0


def main():
    bud = pd.read_csv(os.path.join(EXP, "compute_budget.csv"))
    bud = bud[bud["구분"] == "선별"]
    enr = pd.read_csv(os.path.join(EXP, "enrichment_validation.csv"))

    held_total = None
    base = enr[enr["집합"].str.contains("기준")]
    if len(base):
        held_total = int(base["그중 학습에 안 쓴 것"].iloc[0])

    # 마지막 컷의 앞뒤 수는 적어 두지 않고 결과 파일에서 읽는다.
    fin = pd.read_csv(os.path.join(EXP, "counts_final.csv"))
    fin_n = dict(zip(fin["stage"].astype(str).str.strip(),
                     pd.to_numeric(fin["n"], errors="coerce")))
    n_before = int(fin_n.get("골격당 하나만 남김", 0))
    n_final = int(fin_n.get("최종 후보", 0))

    rows = []
    prev_held = held_total
    for name, n, nxt, enr_key, kind in CUTS:
        if kind == "보고 규모":
            rows.append({
                "컷": name,
                "남긴 수": n_final,
                "다음 단계": "(없음. 마지막 단계)",
                "다음 단계 분자당 코어·초": "",
                "다음 단계 예상 코어·시간": "",
                "예산에 묶였나": "아니오",
                "이 지점의 농축 배수": "",
                "남은 미학습 활성 분자": "",
                "이 컷에서 놓친 미학습 활성": "",
                "근거": (
                    f"뒤에 계산 단계가 없으므로 계산 예산과 무관하다. "
                    f"{n_before:,}개에서 {n_final:,}개로 줄인 것은 보고서에서 구조를 "
                    f"하나씩 싣고 설명할 수 있는 규모로 정한 것이며, 모델이 "
                    f"{n_final}등과 {n_final + 1}등을 구분했다는 뜻이 아니다. "
                    f"{n_final}개는 모두 골격이 서로 다르고 도킹 점수를 가지고 있다. "
                    f"더 넓게 보려면 {n_before:,}개 전체가 "
                    f"experiment/final_shortlist.csv에 그대로 있다"),
            })
            continue
        row = bud[bud["단계"] == nxt].iloc[0]
        per = float(row["분자 하나당 코어·초"])
        hours = n * per / 3600

        held = fold = ""
        lost = ""
        if enr_key is not None:
            e = enr[enr["집합"] == enr_key]
            if len(e):
                held = int(e["그중 학습에 안 쓴 것"].iloc[0])
                fold = float(e["농축 배수"].iloc[0])
                if prev_held:
                    lost = prev_held - held
                prev_held = held

        if kind == "계산 예산":
            why = (f"다음 단계가 분자당 {per:g} 코어·초로 비싸다. "
                   f"{n:,}개로도 {hours:.1f} 코어·시간이 들어 예산 "
                   f"{BUDGET_CORE_HOURS:g} 코어·시간에 가깝다. "
                   f"이 단계만 예산에 실제로 묶였다. "
                   f"(뒤에 용해도 기준을 고치면서 바뀐 후보 몇 개를 같은 설정으로 "
                   f"더 돌렸다. 실제 실행 건수는 docking_results.csv에 있다)")
        else:
            why = (f"다음 단계는 {hours * 60:.2f} 분이면 끝나므로 예산 제약이 없다. "
                   f"이 컷은 농축 {fold}배를 얻는 대신 "
                   f"학습에 안 쓴 활성 분자 {lost}개를 놓치는 선택이다")

        rows.append({
            "컷": name,
            "남긴 수": n,
            "다음 단계": nxt,
            "다음 단계 분자당 코어·초": per,
            "다음 단계 예상 코어·시간": round(hours, 4),
            "예산에 묶였나": "예" if kind == "계산 예산" else "아니오",
            "이 지점의 농축 배수": fold,
            "남은 미학습 활성 분자": held,
            "이 컷에서 놓친 미학습 활성": lost,
            "근거": why,
        })

    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(EXP, "stage_cut_rationale.csv"), index=False,
               encoding="utf-8-sig")

    print("=== 단계별 컷을 정한 근거 ===")
    if held_total:
        print(f"기준: 학습에 쓰지 않은 활성 분자 전체 {held_total:,}개\n")
    for r in rows:
        print(f"[{r['컷']}] {r['남긴 수']:,}개 남김")
        hrs = r["다음 단계 예상 코어·시간"]
        hrs_s = f"{hrs:.4f} 코어·시간" if isinstance(hrs, (int, float)) else "계산 없음"
        print(f"   다음 단계 {r['다음 단계']} · {hrs_s}"
              f" · 예산에 묶였나: {r['예산에 묶였나']}")
        if r["이 지점의 농축 배수"] != "":
            print(f"   농축 {r['이 지점의 농축 배수']}배 · 미학습 활성 "
                  f"{r['남은 미학습 활성 분자']}개 남음 "
                  f"(이 컷에서 {r['이 컷에서 놓친 미학습 활성']}개 놓침)")
        print(f"   {r['근거']}")
        print()
    print("저장: experiment/stage_cut_rationale.csv")


if __name__ == "__main__":
    main()
