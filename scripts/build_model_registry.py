"""쓴 모델과 계산 비용을 하나의 표로 정리한다.

이 연구에는 GPU도 Docker도 없다. 쓸 수 있는 것은 노트북 CPU 코어 18개뿐이다.
그래서 "어떤 모델이 가장 정확한가"가 아니라 "한정된 계산량을 어디에 쓸 것인가"가
설계의 중심이 된다.

깔때기의 순서는 이 표에서 나온다. 분자 하나당 비용이 싼 모델을 앞에 두어 수를
크게 줄이고, 비싼 모델은 이미 줄어든 뒤에만 쓴다. 아래 '분자 하나당 비용'은
추정값이 아니라 실제로 돌린 시간을 처리한 분자 수로 나눈 값이다.

출력(experiment/)
  model_registry.csv   쓴 모델과 그 역할·성능·판정 기준
  compute_budget.csv   단계별 실제 계산량
"""
import csv, os

import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")

# 측정값. 모두 이 PC에서 실제로 돌린 기록이다.
# (단계, 하는 일, 처리한 분자 수, 벽시계 초, 동시에 쓴 코어)
MEASURED = [
    ("1단계 구조 필터", "RDKit 규칙·골격·구조 경보", 2_897_819, 2480.5, 16),
    ("2단계 활성 예측", "LightGBM 전수 채점", 2_274_525, 575.2, 14),
    ("3단계 골격 다양화", "Bemis-Murcko 골격 집계", 50_000, 3.0, 1),
    ("4단계 재채점", "Chemprop D-MPNN 예측", 20_000, 48.4, 1),
    ("5단계 ADMET", "ADMET-AI 다중과제 예측", 2_000, 48.0, 1),
]

# 도킹은 1차 300건을 돌린 뒤, 용해도 기준을 고치면서 바뀐 후보 8건을 같은
# 설정으로 더 돌렸다. 건수를 300으로 적어 두면 docking_results.csv와 어긋나므로
# 실제 실행 기록에서 읽는다. 분자당 비용(62 코어·초)은 1차 실행의 측정값이다.
DOCK_PER_MOL_CORE_SEC = 62.0
DOCK_CORES = 14
_dock_path = os.path.join(EXP, "docking_results.csv")
N_DOCKED = (len(pd.read_csv(_dock_path)) if os.path.exists(_dock_path) else 300)
MEASURED.append((
    "6단계 도킹", "AutoDock Vina 결합 자세 탐색", N_DOCKED,
    DOCK_PER_MOL_CORE_SEC * N_DOCKED / DOCK_CORES, DOCK_CORES))

TRAINING = [
    ("LightGBM 활성 모델", "학습", 2160.5, 14, "models/lgbm_activity.txt"),
    ("Chemprop D-MPNN", "학습", 1800.0, 14, "models/chemprop/model_0/best.pt"),
    ("용해도 MLP·LightGBM", "학습", 60.0, 14, "models/solubility_*"),
]

MODELS = [
    {
        "모델": "RDKit 규칙 필터",
        "종류": "규칙 기반(학습 없음)",
        "무엇을 입력받나": "SMILES 구조식",
        "무엇을 내놓나": "규칙 위반 수, Bemis-Murcko 골격, 구조 경보 일치 여부",
        "판정 기준": "Ro5 위반 2개 이상이면 탈락, PAINS 경보가 있으면 탈락",
        "학습 자료": "없음",
        "성능": "해당 없음. 승인된 CA2 억제제 7종이 모두 통과하는지로 확인했다",
        "왜 이 자리에": "분자 하나당 비용이 가장 싸다. 290만 개를 먼저 줄인다",
        "근거 파일": "experiment/filter_selection_positive_controls.csv",
    },
    {
        "모델": "LightGBM 활성 예측",
        "종류": "경사 부스팅 회귀",
        "무엇을 입력받나": "Morgan 지문 2048비트 + RDKit 기술자 12개",
        "무엇을 내놓나": "예측 pChEMBL (결합력의 로그 척도)",
        "판정 기준": "점수 상위 50,000개만 다음 단계로",
        "학습 자료": "ChEMBL CA2 활성 8,371개 분자, 골격 기준 분할",
        "성능": "시험 MAE 0.710 · R2 0.426 · Spearman 0.591 (처음 보는 골격)",
        "왜 이 자리에": "싸면서도 평균 예측보다 27% 낫다. 전수 채점에 쓸 수 있다",
        "근거 파일": "experiment/model_lgbm_metrics.csv",
    },
    {
        "모델": "Chemprop D-MPNN",
        "종류": "그래프 신경망",
        "무엇을 입력받나": "원자-결합 그래프",
        "무엇을 내놓나": "예측 pChEMBL",
        "판정 기준": "LightGBM 순위와 평균 내어 상위 2,000개만 다음 단계로",
        "학습 자료": "위와 완전히 같은 자료·같은 분할",
        "성능": "시험 MAE 0.725 · R2 0.443 (LightGBM과 사실상 같다)",
        "왜 이 자리에": ("더 비싼데 더 낫지 않았다. 그래서 전수에 쓰지 않고, "
                   "수가 줄어든 뒤 다른 시각으로 다시 보는 데만 쓴다"),
        "근거 파일": "experiment/model_chemprop_metrics.csv, model_agreement.csv",
    },
    {
        "모델": "용해도 예측 MLP",
        "종류": "다층 퍼셉트론 (32,16)",
        "무엇을 입력받나": "Morgan 지문 + 기술자",
        "무엇을 내놓나": "log S (수용해도)",
        "판정 기준": "5단계 입력 2,000개에 적용. 승인약 8종 예측 logS 최솟값 이상 통과",
        "학습 자료": "ESOL(Delaney) 1,128개, 골격 기준 분할",
        "성능": "시험 MAE 0.700 · R2 0.846 (LightGBM 0.722보다 나아 이쪽을 썼다)",
        "왜 이 자리에": "승인약 보정 하한으로 난용성 후보를 걸러 개발가능성을 반영한다",
        "근거 파일": "experiment/model_solubility_metrics.csv, experiment/solubility_threshold_calibration.csv",
    },
    {
        "모델": "ADMET-AI",
        "종류": "Chemprop-RDKit 다중과제 신경망 (TDC 학습)",
        "무엇을 입력받나": "SMILES",
        "무엇을 내놓나": "독성·대사·흡수 등 지표 104개와 승인약 대비 백분위",
        "판정 기준": "hERG·ClinTox의 승인약 대비 백분위가 90을 넘으면 탈락",
        "학습 자료": "TDC 공개 자료 (이 연구에서 다시 학습하지 않음)",
        "성능": ("승인된 녹내장·CA2 약물 8종으로 기준을 보정했다. "
               "채택한 기준에서 8종 모두 통과한다"),
        "왜 이 자리에": "분자당 비용이 중간이다. 수가 2,000개로 준 뒤에 쓴다",
        "근거 파일": "experiment/admet_threshold_calibration.csv",
    },
    {
        "모델": "AutoDock Vina 1.2.5",
        "종류": "물리 기반 도킹(점수함수)",
        "무엇을 입력받나": "리간드 3차원 구조 + 수용체 4M2R 결합 자리",
        "무엇을 내놓나": "결합 자세와 점수 (kcal/mol)",
        "판정 기준": ("쓰지 않는다. 재도킹 검증에 실패해 기록만 한다"),
        "학습 자료": "해당 없음",
        "성능": ("재도킹 RMSD 3.38 A (기준 2.0 A). 설정 7가지를 모두 시도했으나 "
               "원래 자세를 재현하지 못했다"),
        "왜 이 자리에": ("분자당 비용이 다른 모델의 수천 배다. 300개로 줄인 뒤에만 "
                   "돌렸다. 검증에 실패했으므로 거르는 데는 쓰지 않는다"),
        "근거 파일": "experiment/redocking_validation.csv, redocking_sweep.csv",
    },
]

NOT_USED = [
    ("REINVENT", "생성 모델 기반 화학 공간 확장",
     "PyPI에 없고 사전학습 모델은 Zenodo 별도 배포다. 남은 일정 안에 별도 환경을 구성하기 어려워 BRICS 조각 재조합으로 대신했다."),
    ("GNINA v1.3.3", "CNN 점수함수 도킹",
     "NVIDIA GPU와 Docker가 필요하다. 이 PC에는 둘 다 없고 배포 이미지(약 23.6 GB)도 "
     "받지 못했다. 같은 일을 하는 CPU 프로그램인 AutoDock Vina로 대체했다."),
    ("Brenk 구조 경보 필터", "규칙 기반 필터",
     "승인된 CA2 억제제 7종 중 2종(브린졸아미드·아세타졸아미드)을 떨어뜨렸다. "
     "브린졸아미드는 이 연구가 쓰는 결합 자리를 정의한 공결정 리간드다. "
     "근거: experiment/filter_selection_positive_controls.csv"),
    ("Kd 활성 자료", "학습 자료",
     "같은 분자에서 Ki와 Kd가 1 log 이내로 일치한 비율이 55.8%에 그쳤다. "
     "Ki와 IC50은 90.0%로 일치해 둘만 합쳤다. "
     "근거: experiment/activity_scale_agreement.csv"),
    ("ADMET 확률 0.5 임계값", "판정 기준",
     "승인된 녹내장·CA2 약물 8종 중 7종이 탈락했다. 승인약 대비 백분위로 바꿨다. "
     "근거: experiment/admet_threshold_calibration.csv"),
]


def main():
    pd.DataFrame(MODELS).to_csv(os.path.join(EXP, "model_registry.csv"),
                                index=False, encoding="utf-8-sig")

    rows = []
    for stage, what, n, sec, cores in MEASURED:
        core_sec = sec * cores
        rows.append({
            "단계": stage, "하는 일": what, "처리한 분자 수": n,
            "걸린 시간(초)": round(sec, 1), "동시에 쓴 코어": cores,
            "코어·초 합계": round(core_sec, 1),
            "분자 하나당 코어·초": round(core_sec / n, 6),
            "구분": "선별",
        })
    for name, kind, sec, cores, out in TRAINING:
        rows.append({
            "단계": name, "하는 일": kind, "처리한 분자 수": "",
            "걸린 시간(초)": round(sec, 1), "동시에 쓴 코어": cores,
            "코어·초 합계": round(sec * cores, 1),
            "분자 하나당 코어·초": "", "구분": "학습",
        })
    bud = pd.DataFrame(rows)
    bud.to_csv(os.path.join(EXP, "compute_budget.csv"), index=False,
               encoding="utf-8-sig")

    with open(os.path.join(EXP, "models_not_used.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["쓰지 않은 것", "종류", "쓰지 않은 이유"])
        w.writerows(NOT_USED)

    scr = bud[bud.구분 == "선별"].copy()
    scr["분자 하나당 코어·초"] = scr["분자 하나당 코어·초"].astype(float)
    cheapest = scr["분자 하나당 코어·초"].min()
    scr["가장 싼 단계의 몇 배"] = (scr["분자 하나당 코어·초"] / cheapest).round(0)

    # 깔때기를 쓰지 않고 모든 분자에 같은 모델을 돌렸다면 얼마나 걸렸을까.
    # 이 수치가 단계 순서를 이렇게 정한 이유를 가장 분명하게 보여 준다.
    CORES = 14
    LIB = 2_274_525  # 1단계를 통과한 분자 수
    # 한글 열 이름은 itertuples에서 깨진다. 사전으로 꺼낸다.
    what_if = []
    for _, r in scr.iterrows():
        per = float(r["분자 하나당 코어·초"])
        n = int(r["처리한 분자 수"])
        cs = per * LIB
        what_if.append({
            "단계": r["단계"],
            "실제로 돌린 분자 수": n,
            "실제 코어·시간": round(per * n / 3600, 3),
            "전수로 돌렸다면 코어·시간": round(cs / 3600, 1),
            f"전수로 돌렸다면 {CORES}코어로 며칠": round(cs / CORES / 86400, 2),
        })
    wi = pd.DataFrame(what_if)
    wi.to_csv(os.path.join(EXP, "compute_counterfactual.csv"), index=False,
              encoding="utf-8-sig")

    print("=== 분자 하나당 계산 비용 (실제 측정) ===")
    print(scr[["단계", "처리한 분자 수", "분자 하나당 코어·초",
               "가장 싼 단계의 몇 배"]].to_string(index=False))
    total = bud["코어·초 합계"].sum()
    print(f"\n전체 계산량 {total:,.0f} 코어·초 = {total/3600:,.1f} 코어·시간")

    print(f"\n=== 깔때기를 쓰지 않고 {LIB:,}개 전부에 돌렸다면 ===")
    print(wi[["단계", "실제 코어·시간", "전수로 돌렸다면 코어·시간",
              f"전수로 돌렸다면 {CORES}코어로 며칠"]].to_string(index=False))
    dock = wi[wi.단계.str.contains("도킹")].iloc[0]
    print(f"\n도킹만 전수로 돌리면 {CORES}코어로 "
          f"{dock[f'전수로 돌렸다면 {CORES}코어로 며칠']:,.0f}일이 걸린다. "
          f"마감이 이틀 뒤인 과제에서는 불가능하다.")
    print("\n저장: experiment/model_registry.csv, compute_budget.csv, "
          "compute_counterfactual.csv, models_not_used.csv")


if __name__ == "__main__":
    main()
