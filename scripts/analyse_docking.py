"""도킹 결과를 정리하고, 도킹이 쓸 만한지 독립적으로 따져 본다.

재도킹 검증은 이미 실패했다(RMSD 3.26~3.38 Å, 기준 2.0 Å). 그런데 그것은
"결정 구조의 자세를 되찾을 수 있나"를 본 것이고, 점수 자체가 쓸모 있는지는
따로 물어야 한다. 자세를 못 맞춰도 점수는 맞을 수 있기 때문이다.

그래서 두 번째 검사를 한다. 도킹 점수가 활성 모델의 예측과 같은 방향을
가리키는지 본다. 결합이 강할수록 Vina 점수는 낮아지므로, 둘이 맞는다면
음의 상관이 나와야 한다.

두 검사가 모두 실패하면 도킹으로 후보를 거르지 않는다는 결정이 한 번이
아니라 두 번 뒷받침된다.
"""
import os
import sys

import pandas as pd
from scipy.stats import spearmanr

# 윈도우 콘솔 기본 인코딩(cp949)은 줄표(—) 같은 글자를 못 찍고 죽는다.
# 파일은 UTF-8로 잘 저장되는데 화면 출력에서만 멈추는 것이라, 출력 쪽만 바꾼다.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")

# 브린졸아미드를 같은 설정으로 도킹했을 때의 점수. 승인된 CA2 억제제이므로
# 후보가 이보다 좋은 점수를 받는지 보는 기준선이 된다.
REF_DRUG = "브린졸아미드"
REF_SCORE = -7.014


def main():
    d = pd.read_csv(os.path.join(EXP, "docking_results.csv"))
    ok = d[d.status == "ok"].copy()

    # --- 1. 실행 요약. 실패와 시간 초과를 숨기지 않는다 ---
    rows = []
    for st, n in d.status.value_counts().items():
        note = {
            "ok": "정상 종료",
            "timeout": "300초 안에 끝나지 않아 중단",
            "docking_failed": "Vina가 오류로 끝남",
            "worker_error": "준비 단계에서 예외",
        }.get(st, "")
        rows.append({"항목": f"status = {st}", "값": int(n), "설명": note})
    rows += [
        {"항목": "성공률(%)", "값": round(100 * len(ok) / len(d), 1), "설명": f"{len(ok)}/{len(d)}"},
        {"항목": "점수 최저(kcal/mol)", "값": round(float(ok.vina_score.min()), 2), "설명": "가장 좋은 점수"},
        {"항목": "점수 중앙값(kcal/mol)", "값": round(float(ok.vina_score.median()), 2), "설명": ""},
        {"항목": "점수 최고(kcal/mol)", "값": round(float(ok.vina_score.max()), 2), "설명": "가장 나쁜 점수"},
        {"항목": f"{REF_DRUG} 점수", "값": REF_SCORE, "설명": "같은 설정으로 도킹한 승인약"},
        {"항목": f"{REF_DRUG}보다 좋은 후보", "값": int((ok.vina_score < REF_SCORE).sum()),
         "설명": f"{100 * (ok.vina_score < REF_SCORE).mean():.1f}% — 거의 다 통과해 변별력이 없다"},
        {"항목": "시간 초과 평균 소요(초)", "값": round(float(d[d.status == "timeout"].seconds.mean()), 0)
         if (d.status == "timeout").any() else "",
         "설명": "제한 300초에 걸린 것들"},
    ]
    summ = pd.DataFrame(rows)
    summ.to_csv(os.path.join(EXP, "docking_summary.csv"), index=False, encoding="utf-8-sig")

    # --- 2. 도킹 점수가 활성 모델과 같은 방향인가 ---
    s4 = pd.read_csv(os.path.join(EXP, "stage4_rescored.csv"))
    m = s4.merge(ok[["id", "vina_score"]], on="id")

    agree = []
    for col, label in [("pred_pchembl", "LightGBM 예측 활성"),
                       ("pred_chemprop", "Chemprop 예측 활성")]:
        r, p = spearmanr(m[col], m.vina_score)
        # 음의 상관이 나와야 방향이 맞는다
        if p >= 0.05:
            verdict = "상관 없음 (통계적으로 0과 구별되지 않음)"
        elif r < 0:
            verdict = "방향은 맞으나 매우 약함"
        else:
            verdict = "방향이 반대 — 활성이 높다고 본 분자일수록 도킹 점수가 나쁘다"
        agree.append({
            "비교": f"{label} vs Vina 점수",
            "n": len(m),
            "Spearman": round(float(r), 3),
            "p": round(float(p), 4),
            "기대 방향": "음(-)",
            "판정": verdict,
        })
    pd.DataFrame(agree).to_csv(os.path.join(EXP, "docking_agreement.csv"),
                               index=False, encoding="utf-8-sig")

    # --- 3. 결론 ---
    worst = max(abs(a["Spearman"]) for a in agree)
    concl = [
        {"검사": "재도킹 (결정 구조의 자세를 되찾는가)",
         "결과": "실패",
         "근거": "redocking_sweep.csv · 설정 7가지 모두 RMSD 3.26~3.38 Å (기준 2.0 Å)"},
        {"검사": "점수의 변별력 (승인약과 갈라지는가)",
         "결과": "없음",
         "근거": f"후보 {100 * (ok.vina_score < REF_SCORE).mean():.0f}%가 {REF_DRUG}보다 좋은 점수를 받는다"},
        {"검사": "활성 모델과의 일치 (같은 방향을 가리키는가)",
         "결과": "불일치",
         "근거": f"Spearman 절댓값이 최대 {worst:.3f}에 그치고, LightGBM과는 방향이 반대다"},
        {"검사": "종합",
         "결과": "도킹으로 거르지 않는다",
         "근거": "세 검사가 모두 실패했다. 최종 후보 표에는 참고 값으로만 붙인다"},
    ]
    pd.DataFrame(concl).to_csv(os.path.join(EXP, "docking_verdict.csv"),
                               index=False, encoding="utf-8-sig")

    print("=== 도킹 실행 ===")
    for _, r in summ.iterrows():
        print(f"  {r['항목']:<24} {r['값']}  {r['설명']}")
    print("\n=== 활성 모델과의 일치 ===")
    for a in agree:
        print(f"  {a['비교']:<28} Spearman {a['Spearman']:+.3f} (p={a['p']:.4f})")
        print(f"      → {a['판정']}")
    print("\n=== 결론 ===")
    for c in concl:
        print(f"  {c['검사']:<34} {c['결과']}")
    print("\n저장: docking_summary.csv, docking_agreement.csv, docking_verdict.csv")


if __name__ == "__main__":
    main()
