"""보고서에 넣을 그림을 만든다.

입력 파일이 아직 없는 그림은 건너뛰고 그 사실을 알린다. 파이프라인이 진행될
때마다 다시 실행하면 가능한 그림이 늘어난다.
만든 그림의 목록과 설명, 자료 출처는 figures/figure_index.csv에 남긴다.
"""
import csv, os, sys

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.stats import spearmanr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import figstyle as F

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")
F.apply()
INDEX = []


def need(*names):
    paths = [os.path.join(EXP, n) for n in names]
    missing = [n for n, p in zip(names, paths) if not os.path.exists(p)]
    if missing:
        print(f"  건너뜀 (입력 없음: {', '.join(missing)})")
        return None
    return paths


def record(name, title, sources):
    INDEX.append({"file": name, "title": title, "sources": "; ".join(sources)})


# --- 그림 1. 필터 선정 근거: 승인약이 통과하는가 -----------------------------
def fig_filter_calibration():
    print("그림 1 · 필터 선정 근거")
    p = need("filter_selection_positive_controls.csv")
    if not p:
        return
    d = pd.read_csv(p[0])
    fig, ax = plt.subplots(figsize=(7.6, 2.9))
    rules = ["ro5_pass", "pains_pass", "brenk_pass"]
    labels = ["Ro5 위반 ≤ 1", "PAINS 경보", "Brenk 경보"]
    n = len(d)
    vals = [int(d[r].sum()) for r in rules]
    colors = [F.STATUS["good"] if v == n else F.STATUS["critical"] for v in vals]
    bars = ax.barh(labels, vals, color=colors, height=0.34)
    ax.set_xlim(0, n * 1.5)
    ax.set_xticks(range(0, n + 1))
    ax.set_xlabel(f"승인된 CA2 억제제 {n}종 중 통과한 수")
    ax.set_title("구조 경보 필터별 승인약 통과 수")
    for b, v in zip(bars, vals):
        ax.text(v + 0.12, b.get_y() + b.get_height() / 2,
                f"{v}/{n}" + ("" if v == n else "  ← 채택하지 않음"),
                va="center", fontsize=12.1, color=F.INK)
    dropped = d.loc[d.brenk_pass == 0, ["drug", "brenk_rule"]]
    note = " · ".join(f"{r.drug} ({r.brenk_rule[:26]})" for r in dropped.itertuples())
    ax.annotate("Brenk 탈락: " + note, xy=(0, -0.50), xycoords="axes fraction",
                fontsize=10.9, color=F.INK2)
    F.tidy(ax, grid_axis="x")
    F.save(fig, "fig01_filter_calibration.png")
    record("fig01_filter_calibration.png",
           "구조 경보 필터 선정 근거. Brenk는 승인약을 탈락시켜 채택하지 않았다",
           ["experiment/filter_selection_positive_controls.csv"])


# --- 그림 2. 활성 척도를 합쳐도 되는가 ---------------------------------------
def fig_scale_agreement():
    print("그림 2 · 활성 척도 일치도")
    p = need("activity_scale_agreement.csv")
    if not p:
        return
    d = pd.read_csv(p[0]).dropna(subset=["within_1_log_pct"])
    fig, ax = plt.subplots(figsize=(7.0, 2.9))
    colors = [F.STATUS["good"] if v >= 80 else F.STATUS["critical"]
              for v in d.within_1_log_pct]
    ylab = [f"{r.pair}\n겹치는 구조 {int(r.n)}개 · MAE {r.mae:.2f}"
            for r in d.itertuples()]
    bars = ax.barh(ylab, d.within_1_log_pct, color=colors, height=0.34)
    ax.axvline(80, color=F.INK2, linewidth=1.0, linestyle="--")
    ax.text(80, len(d) - 0.42, "병합 기준 80%", fontsize=10.9, color=F.INK2,
            ha="center", va="bottom")
    ax.set_xlim(0, 100)
    ax.set_xlabel("두 척도의 값이 1 log 이내로 일치한 비율 (%)")
    ax.set_title("활성 측정 척도 쌍의 일치도")
    for b, r in zip(bars, d.itertuples()):
        inside = r.within_1_log_pct > 70
        ax.text(r.within_1_log_pct + (-1.5 if inside else 1.5),
                b.get_y() + b.get_height() / 2, f"{r.within_1_log_pct:.0f}%",
                va="center", ha="right" if inside else "left", fontsize=12.1,
                color="#ffffff" if inside else F.INK)
    F.tidy(ax, grid_axis="x")
    F.save(fig, "fig02_scale_agreement.png")
    record("fig02_scale_agreement.png",
           "Ki·IC50·Kd 사이의 일치도. Kd는 합치지 않기로 한 근거",
           ["experiment/activity_scale_agreement.csv"])


# --- 그림 3. 활성 예측 모델 성능 ---------------------------------------------
def fig_activity_model():
    print("그림 3 · 활성 예측 모델")
    p = need("model_lgbm_test_pred.csv", "model_lgbm_metrics.csv")
    if not p:
        return
    pred = pd.read_csv(p[0])
    met = pd.read_csv(p[1])
    t = met[met.split == "test"].iloc[0]
    base = met[met.split.str.contains("기준선")].iloc[0]

    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.9),
                             gridspec_kw={"width_ratios": [1.05, 1]})
    ax = axes[0]
    ax.scatter(pred.pchembl, pred.pred_pchembl, s=9, alpha=0.35,
               color=F.SERIES[0], linewidths=0)
    lo = float(min(pred.pchembl.min(), pred.pred_pchembl.min())) - 0.3
    hi = float(max(pred.pchembl.max(), pred.pred_pchembl.max())) + 0.3
    ax.plot([lo, hi], [lo, hi], color=F.INK2, linewidth=1.2, linestyle="--")
    ax.set_xlim(lo, hi)
    ax.set_ylim(lo, hi)
    ax.set_xlabel("실측 pChEMBL")
    ax.set_ylabel("예측 pChEMBL")
    ax.set_title(f"처음 보는 골격에서의 예측 (n={int(t.n):,})")
    ax.text(0.03, 0.97, f"MAE {t.MAE}\nR² {t.R2}\nSpearman {t.Spearman}",
            transform=ax.transAxes, va="top", fontsize=12.1, color=F.INK)
    F.tidy(ax, grid_axis="both")
    ax.grid(True, color=F.GRID, linewidth=0.8)

    ax = axes[1]
    # 맨 오른쪽은 모델이 아니라 자료 자체의 한계다. 목표값은 Ki와 IC50을 합쳐
    # 만들었는데, 같은 분자를 두 방식으로 쟀을 때 결과가 평균 0.436 log 어긋난다.
    # 모델이 그보다 잘 맞추기를 기대하기는 어렵다.
    # (같은 분자 반복 측정의 표준편차는 중앙값 0인데, 같은 값이 그대로 중복
    #  기록된 경우가 많아 '측정 오차'로 쓰기에 알맞지 않다.)
    agree = pd.read_csv(os.path.join(EXP, "activity_scale_agreement.csv"))
    floor_row = agree[agree.pair == "Ki vs IC50"]
    floor = float(floor_row.mae.iloc[0]) if len(floor_row) else None
    names = ["평균값으로만\n예측", "LightGBM\n(이 연구)", "Ki와 IC50의\n불일치"]
    vals = [float(base.MAE), float(t.MAE), floor]
    colors = [F.SERIES[2], F.SERIES[0], "#c2c2c2"]
    if floor is None:
        names, vals, colors = names[:2], vals[:2], colors[:2]
    bars = ax.bar(names, vals, color=colors, width=0.5)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.025, f"{v:.3f}",
                ha="center", fontsize=12.8, color=F.INK)
    # 글자를 키운 뒤로 이 축 이름이 길어서 왼쪽 그림 제목까지 침범한다.
    ax.set_ylabel("평균 절대오차 (log, 작을수록 좋음)", fontsize=11)
    ax.set_ylim(0, max(vals) * 1.22)
    ax.set_title("기준선·모델·자료 한계의 오차")
    ax.annotate("맨 오른쪽은 모델이 아니라 자료의 한계다. 같은 분자를 Ki와 IC50로\n"
                "쟀을 때의 평균 차이로, 목표값 자체가 이만큼 흔들린다.",
                xy=(0, -0.34), xycoords="axes fraction", fontsize=10.5,
                color=F.INK2)
    F.tidy(ax)
    F.save(fig, "fig03_activity_model.png")
    record("fig03_activity_model.png",
           "활성 예측 모델의 골격 분할 성능과 기준선 비교",
           ["experiment/model_lgbm_test_pred.csv", "experiment/model_lgbm_metrics.csv"])


# --- 그림 4. 용해도 모델 비교 -------------------------------------------------
def fig_solubility():
    print("그림 4 · 용해도 모델 비교")
    p = need("model_solubility_metrics.csv", "model_solubility_test_pred.csv")
    if not p:
        return
    met = pd.read_csv(p[0])
    te = met[met.split == "test"]
    fig, ax = plt.subplots(figsize=(6.2, 3.3))
    names = [m.replace(" 수업 재현", "\n(수업 실습 재현)") for m in te.model]
    colors = [F.SERIES[0], F.SERIES[1], F.SERIES[2]][:len(te)]
    bars = ax.bar(names, te.MAE, color=colors, width=0.48)
    for b, v in zip(bars, te.MAE):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.03, f"{v:.3f}",
                ha="center", fontsize=12.8, color=F.INK)
    ax.set_ylabel("평균 절대오차 (log 단위)")
    ax.set_ylim(0, float(te.MAE.max()) * 1.25)
    ax.set_title("용해도 모델별 시험 오차")
    F.tidy(ax)
    F.save(fig, "fig04_solubility_model.png")
    record("fig04_solubility_model.png",
           "ESOL 자료 골격 분할에서 MLP와 LightGBM 비교",
           ["experiment/model_solubility_metrics.csv"])


# --- 그림 5. ADMET 기준 보정 --------------------------------------------------
def fig_admet_calibration():
    print("그림 5 · ADMET 기준 보정")
    p = need("admet_threshold_calibration.csv")
    if not p:
        return
    d = pd.read_csv(p[0])
    naive = d[d["raw_fail_at_0.5"].notna() & (d["raw_fail_at_0.5"] != "")]
    naive = naive[naive.endpoint.isin(["hERG", "AMES", "DILI",
                                       "Carcinogens_Lagunin", "ClinTox"])]
    n_drugs = d.drug.nunique()
    fail_naive = naive[naive["raw_fail_at_0.5"].astype(float) == 1].drug.nunique()
    hard = d[(d.rule_role == "탈락") & (d.verdict_under_rule != "")]
    fail_adopt = hard[hard.verdict_under_rule == "탈락"].drug.nunique()

    fig, ax = plt.subplots(figsize=(7.0, 2.5))
    labels = ["확률 0.5 기준\n(흔히 쓰는 기본값)", "승인약 대비 백분위 ≤ 90\n(채택)"]
    vals = [fail_naive, fail_adopt]
    colors = [F.STATUS["critical"], F.STATUS["good"]]
    bars = ax.barh(labels, vals, color=colors, height=0.34)
    ax.set_xlim(0, n_drugs * 1.3)
    ax.set_xticks(range(0, n_drugs + 1))
    ax.set_xlabel(f"승인된 녹내장·CA2 약물 {n_drugs}종 중 탈락한 수")
    ax.set_title("ADMET 판정 기준별 승인약 탈락 수")
    for b, v in zip(bars, vals):
        y = b.get_y() + b.get_height() / 2
        if v == 0:
            ax.plot([0], [y], marker="|", color=F.STATUS["good"],
                    markersize=12, markeredgewidth=2.5)
        ax.text(v + 0.18, y, f"{v}종" + ("  (모두 통과)" if v == 0 else ""),
                va="center", fontsize=12.8, color=F.INK)
    F.tidy(ax, grid_axis="x")
    F.save(fig, "fig05_admet_calibration.png")
    record("fig05_admet_calibration.png",
           "ADMET 판정 기준 보정. 확률 0.5를 쓰면 승인약 대부분이 탈락한다",
           ["experiment/admet_threshold_calibration.csv"])


# --- 그림 6. 전체 분자의 활성 점수 분포 --------------------------------------
def fig_score_distribution():
    print("그림 6 · 활성 점수 분포")
    p = need("stage2_score_histogram.csv", "counts_stage2.csv")
    if not p:
        return
    h = pd.read_csv(p[0])
    c = pd.read_csv(p[1])
    cut_row = c[c.stage.str.contains("상위 선택")]
    cut = None
    if len(cut_row):
        import re
        m = re.search(r"([\d.]+)", str(cut_row.note.iloc[0]))
        cut = float(m.group(1)) if m else None

    fig, ax = plt.subplots(figsize=(7.6, 3.6))
    mid = (h.bin_low + h.bin_high) / 2
    colors = [F.SEQ[2] if (cut is None or m < cut) else F.SERIES[0] for m in mid]
    ax.bar(mid, h.n, width=0.095, color=colors, linewidth=0)
    if cut is not None:
        ax.axvline(cut, color=F.INK, linewidth=1.2)
        ax.text(cut + 0.08, h.n.max() * 0.92, f"상위 선택 기준 {cut:.2f}",
                fontsize=11.6, color=F.INK)
    nz = h[h.n > 0]
    ax.set_xlim(float(nz.bin_low.min()) - 0.2, float(nz.bin_high.max()) + 0.2)
    ax.set_xlabel("예측 pChEMBL (오른쪽일수록 강한 결합 예측)")
    ax.set_ylabel("분자 수")
    ax.set_title(f"1단계 통과 {int(h.n.sum()):,}개의 활성 예측 점수 분포")
    F.tidy(ax)
    F.save(fig, "fig06_score_distribution.png")
    record("fig06_score_distribution.png",
           "1단계 통과 분자 전체의 활성 예측 점수 분포와 상위 선택 기준",
           ["experiment/stage2_score_histogram.csv", "experiment/counts_stage2.csv"])


# --- 그림 7. 단계별 후보 수(깔때기) -------------------------------------------
def fig_funnel():
    print("그림 7 · 단계별 후보 수")
    p = need("counts_funnel.csv")
    if not p:
        return
    d = pd.read_csv(p[0])
    d = d[d["남은 수"].notna() & (d["남은 수"].astype(str) != "")]
    if d.empty:
        print("  건너뜀 (아직 채워진 단계가 없음)")
        return
    d = d.copy()
    d["n"] = d["남은 수"].astype(int)

    fig, ax = plt.subplots(figsize=(7.6, 0.44 * len(d) + 1.3))
    y = range(len(d))[::-1]
    ax.barh(list(y), d.n, color=F.SEQ[3], height=0.42)
    ax.set_yticks(list(y))
    ax.set_yticklabels(d["단계"])
    ax.set_xscale("log")
    ax.set_xlabel("남은 분자 수 (로그 눈금)")
    ax.set_title("단계별로 남은 후보 수")
    for yy, (n, why) in zip(y, zip(d.n, d["무엇을 걸렀는지"])):
        ax.text(n * 1.25, yy, f"{n:,}", va="center", fontsize=12.1, color=F.INK)
    ax.set_xlim(float(d.n.min()) / 4, float(d.n.max()) * 12)
    F.tidy(ax, grid_axis="x")
    F.save(fig, "fig07_funnel.png")
    record("fig07_funnel.png", "단계별로 남은 후보 수",
           ["experiment/counts_funnel.csv"])


# --- 그림 8. 농축 검증 -------------------------------------------------------
def fig_enrichment():
    print("그림 8 · 농축 검증")
    p = need("enrichment_validation.csv")
    if not p:
        return
    d = pd.read_csv(p[0])
    d = d[d["농축 배수"].astype(str) != ""]
    fig, ax = plt.subplots(figsize=(7.4, 3.5))
    x = range(len(d))
    vals = d["농축 배수"].astype(float)
    # 물리화학 필터는 농축을 만들지 않는다. 모델 단계와 구분해서 칠한다.
    colors = [F.SEQ[1] if v < 2 else F.SERIES[0] for v in vals]
    bars = ax.bar(list(x), vals, color=colors, width=0.55)
    ax.set_yscale("log")
    ax.set_xticks(list(x))
    ax.set_xticklabels([s.replace(" ", "\n", 1) for s in d["집합"]], fontsize=11.2)
    ax.set_ylabel("농축 배수 (로그 눈금)")
    ax.set_title("학습에 쓰지 않은 활성 분자의 단계별 농축")
    for b, v, n in zip(bars, vals, d["그중 학습에 안 쓴 것"]):
        ax.text(b.get_x() + b.get_width() / 2, v * 1.15,
                f"{v:.0f}배" if v >= 2 else f"{v:.2f}배",
                ha="center", fontsize=12.1, color=F.INK)
    ax.set_ylim(0.5, float(vals.max()) * 3.5)
    ax.annotate("물리화학 필터만으로는 농축이 생기지 않는다. "
                "농축은 모델 단계에서 만들어진다.",
                xy=(0, -0.30), xycoords="axes fraction", fontsize=10.9,
                color=F.INK2)
    F.tidy(ax)
    F.save(fig, "fig08_enrichment.png")
    record("fig08_enrichment.png",
           "단계별 농축 배수. 학습에 쓰지 않은 활성 분자만으로 계산",
           ["experiment/enrichment_validation.csv"])


# --- 그림 9. 두 활성 모델 비교 ------------------------------------------------
def fig_model_comparison():
    print("그림 9 · 두 활성 모델 비교")
    p = need("model_lgbm_metrics.csv", "model_chemprop_metrics.csv",
             "model_lgbm_test_pred.csv", "model_chemprop_test_pred.csv")
    if not p:
        return
    ml = pd.read_csv(p[0])
    mc = pd.read_csv(p[1])
    tl = ml[ml.split == "test"].iloc[0]
    tc = mc[mc.split == "test"].iloc[0]

    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.8),
                             gridspec_kw={"width_ratios": [1, 1.05]})
    ax = axes[0]
    # 눈금 이름에 설명을 붙이면 글자가 커졌을 때 옆 이름과 닿는다.
    # 이름은 짧게 두고 좋고 나쁨의 방향은 아래 한 줄로 적는다.
    labels = ["MAE", "RMSE", "R²"]
    lg = [float(tl.MAE), float(tl.RMSE), float(tl.R2)]
    cp = [float(tc.MAE), float(tc.RMSE), float(tc.R2)]
    xx = np.arange(len(labels))
    w = 0.33
    ax.bar(xx - w / 2 - 0.01, lg, width=w, color=F.SERIES[0], label="LightGBM (지문)")
    ax.bar(xx + w / 2 + 0.01, cp, width=w, color=F.SERIES[1],
           label="Chemprop (그래프 신경망)")
    for i, (a_, b_) in enumerate(zip(lg, cp)):
        # 두 막대가 붙어 있어 같은 높이에 적으면 숫자끼리 닿는다. 층을 나눈다.
        ax.text(i - w / 2 - 0.01, a_ + 0.055, f"{a_:.3f}", ha="center",
                fontsize=10.5, color=F.INK)
        ax.text(i + w / 2 + 0.01, b_ + 0.015, f"{b_:.3f}", ha="center",
                fontsize=10.5, color=F.INK)
    ax.set_xticks(xx)
    ax.set_xticklabels(labels, fontsize=12.5)
    ax.set_ylim(0, max(lg + cp) * 1.45)
    ax.set_title("두 활성 모델의 시험 성능")
    ax.set_xlabel("MAE·RMSE는 작을수록, R²는 클수록 좋다", fontsize=11)
    ax.legend(loc="upper right", ncol=1, fontsize=10.9)
    F.tidy(ax)

    ax = axes[1]
    da = pd.read_csv(p[2])[["smiles", "pred_pchembl"]].rename(
        columns={"pred_pchembl": "lgbm"})
    db = pd.read_csv(p[3])[["smiles", "pred_pchembl"]].rename(
        columns={"pred_pchembl": "chemprop"})
    m = da.merge(db, on="smiles").drop_duplicates("smiles")
    ax.scatter(m.lgbm, m.chemprop, s=9, alpha=0.35, color=F.SERIES[0],
               linewidths=0)
    lo = float(min(m.lgbm.min(), m.chemprop.min())) - 0.2
    hi = float(max(m.lgbm.max(), m.chemprop.max())) + 0.2
    ax.plot([lo, hi], [lo, hi], color=F.INK2, linewidth=1.2, linestyle="--")
    ax.set_xlim(lo, hi)
    ax.set_ylim(lo, hi)
    ax.set_xlabel("LightGBM 예측")
    ax.set_ylabel("Chemprop 예측")
    rho = spearmanr(m.lgbm, m.chemprop).statistic
    ax.set_title("두 모델의 예측값 비교")
    note = f"Spearman {rho:.3f}\n(시험 집합 n={len(m):,})"
    s4 = os.path.join(EXP, "stage4_all_rescored.csv")
    if os.path.exists(s4):
        d4 = pd.read_csv(s4, usecols=["pred_pchembl", "pred_chemprop"])
        r4 = spearmanr(d4.pred_pchembl, d4.pred_chemprop).statistic
        note += (f"\n\n상위 후보 {len(d4):,}개에서는 {r4:.3f}.\n"
                 f"점수 폭이 좁아 순위가 쉽게 뒤집힌다.")
    ax.text(0.03, 0.97, note, transform=ax.transAxes, va="top", fontsize=11.6,
            color=F.INK)
    F.tidy(ax, grid_axis="both")
    ax.grid(True, color=F.GRID, linewidth=0.8)
    F.save(fig, "fig09_model_comparison.png")
    record("fig09_model_comparison.png",
           "지문 기반 모델과 그래프 신경망의 성능·예측 비교",
           ["experiment/model_lgbm_metrics.csv",
            "experiment/model_chemprop_metrics.csv"])


# --- 그림 10. 계산 비용과 단계 순서 -------------------------------------------
def fig_compute_budget():
    print("그림 10 · 계산 비용")
    p = need("compute_budget.csv", "compute_counterfactual.csv")
    if not p:
        return
    b = pd.read_csv(p[0])
    b = b[b["구분"] == "선별"].copy()
    b["per"] = b["분자 하나당 코어·초"].astype(float)
    cf = pd.read_csv(p[1])

    from matplotlib.ticker import FuncFormatter

    def plain(v, _=None):
        """로그 축 지수의 마이너스 기호가 한글 글꼴에 없어 깨진다. 숫자로 쓴다."""
        if v >= 1:
            return f"{v:,.0f}"
        return f"{v:g}"

    fig, axes = plt.subplots(1, 2, figsize=(10.0, 3.6),
                             gridspec_kw={"width_ratios": [1.5, 1]})
    ax = axes[0]
    # 글자를 키우면 '활성 예측'과 '골격 다양화'가 서로 닿는다. 뜻이 통하는
    # 선에서 가장 긴 이름을 줄인다.
    short = {"골격 다양화": "다양화", "활성 예측": "활성 예측", "구조 필터": "구조 필터"}
    lab = []
    for s in b["단계"]:
        head, _, tail = s.partition(" ")
        lab.append(f"{head}\n{short.get(tail, tail)}")
    x = list(range(len(b)))
    ax.bar(x, b.per, color=F.SEQ[4], width=0.5)
    ax.set_yscale("log")
    ax.set_xticks(x)
    ax.set_xticklabels(lab, fontsize=10.9)
    ax.yaxis.set_major_formatter(FuncFormatter(plain))
    ax.set_ylabel("분자 하나당 코어·초 (로그 눈금)")
    ax.set_title("단계별 분자 하나당 계산 비용")
    for xx, v in zip(x, b.per):
        ax.text(xx, v * 1.7, f"{v:,.3g}", ha="center", fontsize=11.2, color=F.INK)
    ax.set_ylim(b.per.min() / 5, b.per.max() * 60)
    F.tidy(ax)

    # 오른쪽은 그림이 아니라 숫자 하나다. 막대 6개 중 5개가 눈에 보이지도 않는
    # 값이라 막대그래프로 그리면 오히려 읽기 어렵다.
    ax = axes[1]
    ax.axis("off")
    col = [c for c in cf.columns if "며칠" in c][0]
    dock = cf[cf["단계"].str.contains("도킹")].iloc[0]
    days = float(dock[col])
    # 전수의 기준이 되는 개수도 파일에서 읽는다. 숫자를 코드에 박아 두면
    # 자료가 바뀌었을 때 그림만 옛날 값을 말하게 된다.
    fun = pd.read_csv(os.path.join(EXP, "counts_funnel.csv"))
    n_all = int(fun[fun["단계"].str.contains("PAINS")]["남은 수"].iloc[0])
    ax.text(0.5, 0.80, f"도킹을 {n_all/1e4:,.0f}만 개 전부에 돌렸다면", ha="center",
            fontsize=13.5, color=F.INK2, transform=ax.transAxes)
    ax.text(0.5, 0.44, f"{days:,.0f}일", ha="center", fontsize=52,
            color=F.STATUS["critical"], transform=ax.transAxes, fontweight="bold")
    ax.text(0.5, 0.26, f"14코어 기준 · {float(dock['전수로 돌렸다면 코어·시간']):,.0f} 코어·시간",
            ha="center", fontsize=12.1, color=F.INK2, transform=ax.transAxes)
    ax.text(0.5, 0.08,
            f"실제로는 {int(float(dock['실제로 돌린 분자 수'])):,}개만 돌려 "
            f"{float(dock['실제 코어·시간']):.1f} 코어·시간을 썼다",
            ha="center", fontsize=12.1, color=F.INK, transform=ax.transAxes)
    F.save(fig, "fig10_compute_budget.png")
    record("fig10_compute_budget.png",
           "단계별 계산 비용과, 깔때기를 쓰지 않았을 때의 소요 시간",
           ["experiment/compute_budget.csv",
            "experiment/compute_counterfactual.csv"])


# --- 그림 11. 재도킹 검증 실패 ------------------------------------------------
def fig_redocking():
    print("그림 11 · 재도킹 검증")
    p = need("redocking_sweep.csv")
    if not p:
        return
    d = pd.read_csv(p[0])
    d = d[d["RMSD(A)"].notna()].copy()
    if d.empty:
        print("  건너뜀 (RMSD 값이 없음)")
        return
    d["rmsd"] = d["RMSD(A)"].astype(float)

    # 오른쪽 칸에 점수 분포를 같이 둔다. 재도킹 실패는 "자세를 못 맞춘다"는
    # 뜻이고, 점수 분포는 "점수로 갈라내지도 못한다"는 뜻이라 서로 다른
    # 근거다. 둘을 나란히 두어야 도킹을 뺀 이유가 한눈에 읽힌다.
    dk = os.path.join(EXP, "docking_results.csv")
    has_scores = os.path.exists(dk)
    if has_scores:
        fig, axes = plt.subplots(1, 2, figsize=(11.4, 3.5),
                                 gridspec_kw={"width_ratios": [1, 1]})
        ax = axes[0]
    else:
        fig, ax = plt.subplots(figsize=(7.4, 3.3))
    y = list(range(len(d)))[::-1]
    colors = [F.STATUS["good"] if v <= 2.0 else F.STATUS["critical"]
              for v in d.rmsd]
    ax.barh(y, d.rmsd, color=colors, height=0.42)
    ax.axvline(2.0, color=F.INK, linewidth=1.2, linestyle="--")
    ax.text(2.06, len(d) - 0.5, "성공 기준 2.0 Å", fontsize=11.6, color=F.INK,
            va="top")
    ax.set_yticks(y)
    ax.set_yticklabels(d["설정"], fontsize=11.6)
    ax.set_xlabel("원래 결정 구조 자세와의 차이 RMSD (Å, 작을수록 좋음)")
    ax.set_title("재도킹 설정별 RMSD")
    ax.set_xlim(0, float(d.rmsd.max()) * 1.35)
    for yy, v in zip(y, d.rmsd):
        ax.text(v + 0.06, yy, f"{v:.2f}", va="center", fontsize=11.6, color=F.INK)
    ax.annotate("설정을 7가지로 바꿔도 모두 실패했다.",
                xy=(0, -0.30), xycoords="axes fraction", fontsize=10.9,
                color=F.INK2)
    F.tidy(ax, grid_axis="x")

    srcs = ["experiment/redocking_sweep.csv"]
    if has_scores:
        ax = axes[1]
        dr = pd.read_csv(dk)
        ok = dr[dr.status == "ok"]
        ref = -7.014  # 같은 설정으로 도킹한 브린졸아미드
        ax.hist(ok.vina_score, bins=24, color=F.SERIES[0], edgecolor="white",
                linewidth=0.6)
        ax.axvline(ref, color=F.INK, linewidth=1.3, linestyle="--")
        pct = 100 * (ok.vina_score < ref).mean()
        ax.annotate(f"승인약 브린졸아미드 {ref:.1f}\n후보 {pct:.0f}%가 이보다 좋다",
                    xy=(ref, ax.get_ylim()[1] * 0.97), xytext=(6, 0),
                    textcoords="offset points", fontsize=11.0, color=F.INK,
                    va="top", ha="left")
        ax.set_xlabel("Vina 점수 (kcal/mol, 낮을수록 좋음)")
        ax.set_ylabel("후보 수")
        ax.set_title(f"후보의 Vina 점수 분포 (n={len(ok):,})")
        ax.annotate("승인약보다 좋은 점수를 거의 다 받아 버린다.\n"
                    "따라서 도킹 점수로 거르지 않고 기록만 한다.",
                    xy=(0, -0.30), xycoords="axes fraction", fontsize=10.9,
                    color=F.INK2)
        F.tidy(ax)
        srcs.append("experiment/docking_results.csv")

    F.save(fig, "fig11_redocking.png")
    record("fig11_redocking.png",
           "도킹을 거르는 데 쓰지 않은 이유. 자세도 못 맞추고 점수로도 갈라내지 못한다",
           srcs)


# --- 그림 12. 최종 후보 구조 --------------------------------------------------
def fig_final_structures():
    print("그림 12 · 최종 후보 구조")
    p = need("final_candidates.csv")
    if not p:
        return
    from rdkit import Chem, RDLogger
    from rdkit.Chem import Draw
    from rdkit.Chem.Draw import rdMolDraw2D
    RDLogger.DisableLog("rdApp.*")

    d = pd.read_csv(p[0]).head(8)
    mols, legends = [], []
    zn = Chem.MolFromSmarts("[SX4](=O)(=O)[NX3;H2,H1]")
    highlights = []
    for r in d.itertuples():
        m = Chem.MolFromSmiles(r.smiles)
        if m is None:
            continue
        mols.append(m)
        # 아연에 붙는 작용기를 눈에 띄게 칠한다
        match = m.GetSubstructMatch(zn)
        highlights.append(list(match) if match else [])
        # RDKit 격자는 여러 줄 범례를 칸 안에 제대로 넣지 못해 줄이 겹친다.
        # 한 줄로 쓴다. MW·cLogP는 본문 표에 있으므로 여기서는 뺀다.
        legends.append(f"{r.순위}. {r.id}  "
                       f"예측 {r.pred_pchembl:.1f}/{r.pred_chemprop:.1f}")
    if not mols:
        print("  건너뜀 (구조를 읽지 못함)")
        return
    # 범례가 들어갈 아래 여백을 넉넉히 주고 글자도 키운다. 이 그림은 폭이
    # 좁아 보고서에서 많이 줄지 않으므로, 원본에서 작게 그리면 그대로 작다.
    opts = rdMolDraw2D.MolDrawOptions()
    opts.legendFontSize = 20
    opts.legendFraction = 0.22
    img = Draw.MolsToGridImage(
        mols, molsPerRow=4, subImgSize=(360, 340), legends=legends,
        highlightAtomLists=highlights, useSVG=False, drawOptions=opts)
    path = os.path.join(F.FIGDIR, "fig12_final_structures.png")
    data = img.data if hasattr(img, "data") else img
    if isinstance(data, bytes):
        with open(path, "wb") as f:
            f.write(data)
    else:
        img.save(path)
    print("  저장 fig12_final_structures.png")
    record("fig12_final_structures.png",
           "최종 후보 상위 8개의 구조. 색칠한 부분은 아연에 붙는 1차 설폰아미드이고, "
           "옆 숫자는 예측 pChEMBL(LightGBM/Chemprop)이다",
           ["experiment/final_candidates.csv"])


# --- 그림 13. 화학 공간 확장 --------------------------------------------------
def fig_chemical_space():
    print("그림 13 · 화학 공간 확장")
    p = need("generated_molecules.csv", "stage4_rescored.csv",
             "counts_generated.csv")
    if not p:
        return
    gen = pd.read_csv(p[0])
    s4 = pd.read_csv(p[1])
    cnt = pd.read_csv(p[2])

    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.5))
    ax = axes[0]
    bins = np.linspace(min(gen.pred_pchembl.min(), s4.pred_pchembl.min()),
                       max(gen.pred_pchembl.max(), s4.pred_pchembl.max()), 36)
    ax.hist(s4.pred_pchembl, bins=bins, color=F.SERIES[0], alpha=0.75,
            label=f"ChEMBL 상위 후보 (n={len(s4):,})", linewidth=0)
    ax.hist(gen.pred_pchembl, bins=bins, color=F.SERIES[1], alpha=0.75,
            label=f"새로 만든 분자 (n={len(gen):,})", linewidth=0)
    ax.set_xlabel("예측 pChEMBL")
    ax.set_ylabel("분자 수")
    # 두 패널이 나란히 서므로 제목이 길면 서로 닿는다. 누가 누구인지는
    # 범례와 눈금이 말해 주므로, 제목은 무엇을 그렸는지만 짧게 적는다.
    ax.set_title("예측 점수 분포")
    ax.legend(loc="upper right", fontsize=10.9)
    F.tidy(ax)

    ax = axes[1]
    new_scaf = len(set(gen.scaffold) - set(s4.scaffold))
    vals = [s4.scaffold.nunique(), gen.scaffold.nunique(), new_scaf]
    names = ["ChEMBL\n상위 후보", "새로 만든\n분자", "그중 ChEMBL에\n없던 새 골격"]
    colors = [F.SERIES[0], F.SERIES[1], F.SERIES[2]]
    xs = list(range(len(names)))
    bars = ax.bar(xs, vals, color=colors, width=0.5)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + max(vals) * 0.02, f"{v:,}",
                ha="center", fontsize=12.8, color=F.INK)
    ax.set_ylim(0, max(vals) * 1.2)
    ax.set_xticks(xs)
    ax.set_xticklabels(names, fontsize=10.9)
    # 축 이름을 따로 두면 숫자와 겹친다. 세는 대상을 제목이 밝힌다.
    ax.set_title("서로 다른 골격 수")
    F.tidy(ax)
    F.save(fig, "fig13_chemical_space.png")
    record("fig13_chemical_space.png",
           "ChEMBL 후보와 새로 만든 분자의 점수 분포 및 골격 다양성 비교",
           ["experiment/generated_molecules.csv",
            "experiment/chemical_space_comparison.csv"])


# --- 그림 14. 표적 선정 ---------------------------------------------------------
def fig_target_selection():
    """녹내장 후보 5종 가운데 왜 CA2였는지.

    연관도만 보면 ADRB2가 앞선다. 그래서 왼쪽에 연관도를 그대로 그리고,
    오른쪽에 두 표적이 서로 앞서는 지점을 나란히 둔다. 어느 한쪽이 모든
    항목에서 이기지 않는다는 것이 이 그림이 보여 줄 내용이다.
    """
    print("그림 14 · 표적 선정")
    p = need("target_selection.csv")
    if not p:
        return
    d = pd.read_csv(p[0])
    cand = d[d.group == "녹내장"].sort_values("opentargets_assoc_score")
    ctrl = d[d.group != "녹내장"]

    fig, axes = plt.subplots(1, 2, figsize=(10.2, 3.5),
                             gridspec_kw={"width_ratios": [1, 1.12]})

    # 왼쪽: 녹내장 후보 5종의 연관도. 고른 것과 1위를 색으로 가른다.
    ax = axes[0]
    colors = [F.SERIES[0] if s == "CA2" else F.SERIES[1] if s == "ADRB2"
              else "#c2c2c2" for s in cand.symbol]
    bars = ax.barh(cand.symbol, cand.opentargets_assoc_score, color=colors,
                   height=0.46)
    v0 = float(cand.opentargets_assoc_score.min())
    v1 = float(cand.opentargets_assoc_score.max())
    # 축은 0에서 시작한다. 0.61부터 그리면 막대 길이의 비가 실제 값의 비와
    # 달라져, 1.6%밖에 차이 나지 않는 ADRB2가 CA2의 세 배처럼 보인다.
    # 다섯 종이 사실상 같다는 것이 이 그림이 보여 줄 내용이다.
    hi = 1.0
    ax.set_xlim(0, hi)
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_xlabel("Open Targets 녹내장 연관도 (0~1)")
    ax.set_title("녹내장 후보 5종의 연관도")
    # 값을 막대 안에 적으면 짧은 막대에서 넘치고, 밖에 적으면 옆 꼬리표와
    # 부딪친다. 이름 아래로 내리면 둘 다 피한다.
    ax.set_yticks(range(len(cand)))
    ax.set_yticklabels([f"{r.symbol}\n{r.opentargets_assoc_score:.4f}"
                        for r in cand.itertuples()], fontsize=11.6)
    for b, v, s in zip(bars, cand.opentargets_assoc_score, cand.symbol):
        tag = "← 고름" if s == "CA2" else "← 연관도 1위" if s == "ADRB2" else ""
        if tag:
            ax.text(v + hi * 0.025, b.get_y() + b.get_height() / 2, tag,
                    va="center", ha="left", fontsize=11.2, color=F.INK)
    note = f"다섯 종은 {v1 - v0:.4f} 안에 모여 있다. 연관도만으로는 고를 수 없다."
    if len(ctrl):
        note += f"\n{', '.join(ctrl.symbol)}은 수업 예시 대조군이라 연관도 값이 없어 뺐다."
    ax.annotate(note, xy=(0, -0.40), xycoords="axes fraction", fontsize=10.5,
                color=F.INK2)
    F.tidy(ax, grid_axis="x")

    # 오른쪽: 앞선 두 종만. 수를 세는 항목이라 한 로그 축에 함께 둔다.
    ax = axes[1]
    a = d[d.symbol == "CA2"].iloc[0]
    b2 = d[d.symbol == "ADRB2"].iloc[0]
    rows = [("활성 기록", "pchembl_activities"),
            ("2.5 Å 이하\n결합 구조", "pdb_holo_le_2.5A"),
            ("승인약", "approved_drugs_n")]
    yy = np.arange(len(rows))
    h = 0.34
    av = [float(a[k]) for _, k in rows]
    bv = [float(b2[k]) for _, k in rows]
    ax.barh(yy + h / 2 + 0.01, av, height=h, color=F.SERIES[0], label="CA2")
    ax.barh(yy - h / 2 - 0.01, bv, height=h, color=F.SERIES[1], label="ADRB2")
    ax.set_xscale("log")
    ax.set_xlim(1, max(av + bv) * 9)
    ax.set_yticks(yy)
    ax.set_yticklabels([n for n, _ in rows], fontsize=11.6)
    ax.set_xlabel("개수 (로그 눈금)")
    ax.set_title("CA2와 ADRB2의 지표 비교")
    for i, (v1, v2) in enumerate(zip(av, bv)):
        ax.text(v1 * 1.3, i + h / 2 + 0.01, f"{int(v1):,}", va="center",
                fontsize=11.6, color=F.INK)
        ax.text(v2 * 1.3, i - h / 2 - 0.01, f"{int(v2):,}", va="center",
                fontsize=11.6, color=F.INK)
    # 승인약 행의 막대가 짧아 오른쪽 위가 비어 있다. 범례를 거기 둔다.
    ax.legend(loc="upper right", fontsize=11.2)
    F.tidy(ax, grid_axis="x")

    F.save(fig, "fig14_target_selection.png")
    record("fig14_target_selection.png",
           "녹내장 표적 후보 비교와 CA2 선정 근거",
           ["experiment/target_selection.csv"])


def main():
    print("=== 그림 생성 ===")
    for fn in (fig_target_selection,
               fig_filter_calibration, fig_scale_agreement, fig_activity_model,
               fig_solubility, fig_admet_calibration, fig_score_distribution,
               fig_funnel, fig_enrichment, fig_model_comparison,
               fig_compute_budget, fig_redocking, fig_final_structures,
               fig_chemical_space):
        try:
            fn()
        except Exception as e:
            print(f"  !! {fn.__name__} 실패: {type(e).__name__}: {e}")
    if INDEX:
        with open(os.path.join(F.FIGDIR, "figure_index.csv"), "w", newline="",
                  encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=["file", "title", "sources"])
            w.writeheader()
            w.writerows(INDEX)
        print(f"\n그림 {len(INDEX)}장 · 목록 figures/figure_index.csv")


if __name__ == "__main__":
    main()
