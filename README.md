# 녹내장 표적 CA2 가상 스크리닝

딥러닝 기말 프로젝트. ChEMBL 전체 2,897,819개 화합물에서 출발해 녹내장 치료
표적인 **탄산무수화효소 II(CA2, CHEMBL205)**에 대한 후보 화합물을 추렸다.

이 저장소의 모든 숫자는 실제로 돌린 계산에서 나온 것이다. 실패한 계산도
그대로 남겼다.

## 한 문장 요약

GPU 없는 노트북에서 분자당 비용과 처리 분자 수를 함께 고려해 290만 개를 30개로
줄였다. 모든 판정 기준은 **승인된 약으로 먼저 검증한 뒤** 정했다.

## 결과 요약

| 항목 | 값 | 근거 파일 |
|---|---|---|
| 출발 화합물 | 2,897,819 | `experiment/counts_funnel.csv` |
| 최종 후보 | 30 | `experiment/final_candidates.csv` |
| 농축 배수(학습에 쓰지 않은 활성 분자 기준) | 102배 | `experiment/enrichment_validation.csv` |
| 활성 예측 성능(처음 보는 골격) | MAE 0.710 log | `experiment/model_lgbm_metrics.csv` |
| 도킹 | **쓸 수 없다고 판정** (검사 3가지 모두 실패) | `experiment/docking_verdict.csv` |
| 총 계산량 | 34.2 코어·시간 | `experiment/compute_budget.csv` |

### 과제가 요구한 세 가지 거름 기준을 무엇으로 했나

| 과제가 요구한 것 | 이 연구가 쓴 것 | 근거 파일 |
|---|---|---|
| 약효 — 타겟 단백질 **결합 강도** (도구로 GNINA 지목) | ChEMBL의 CA2 실측 활성(pChEMBL)으로 학습한 회귀 모델 2개. 2·4단계에서 걸렀다 | `model_lgbm_metrics.csv`, `model_chemprop_metrics.csv` |
| 물리화학적 성질 (solubility, logP 등) | 1단계 Ro5(분자량·cLogP·HBD·HBA), 5단계 용해도 하한 | `counts_funnel.csv`, `solubility_threshold_calibration.csv` |
| ADMET | ADMET-AI 104개 지표, 승인약 백분위로 보정한 기준 | `admet_threshold_calibration.csv` |

**결합 강도를 안 쓴 것이 아니다.** 구조 기반 도킹 대신 리간드 기반 예측으로 썼다.
GNINA는 NVIDIA GPU와 Docker가 필요해 쓰지 못했고(아래 표), 대체한 AutoDock Vina
점수도 검증에 실패해 거르는 데 쓰지 않았다. 그 판단의 근거가 다음 절이다.

### 도킹을 거르는 데 쓰지 않은 이유

도킹은 흔히 쓰는 방법이라 일단 돌려 봤다. 308건을 돌려 289건이 성공했고
(시간 초과 18, 오류 1), 최종 후보 30개는 모두 점수를 가지고 있다.
그런데 쓸 만한지 따져 보니 세 가지 검사가 모두 실패했다.

| 검사 | 묻는 것 | 결과 |
|---|---|---|
| 재도킹 | 결정 구조에 있던 자세를 되찾는가 | 설정 7가지 모두 RMSD 3.26~3.38 Å (기준 2.0 Å) |
| 변별력 | 좋은 분자와 나쁜 분자를 가르는가 | 후보 89%가 승인약 브린졸아미드보다 좋은 점수 |
| 일치도 | 활성 모델과 같은 방향을 가리키는가 | Spearman +0.138 / −0.093. LightGBM과는 **방향이 반대** |

CA2는 활성 부위에 아연 이온이 있는 금속효소다. Vina의 점수 함수는 금속 배위를
제대로 다루지 못한다. 세 결과 모두 그 한계와 맞는다.

그래서 도킹 점수로 후보를 거르지도, 순위를 매기지도 않았다. 최종 후보 표에는
참고 값으로만 붙어 있다. 근거: `experiment/docking_verdict.csv`,
`docking_agreement.csv`, `redocking_sweep.csv`

### 뜻하지 않게 얻은 검증

최종 후보 30개 중 3개는 학습 자료에 없었는데 ChEMBL에 CA2 활성이 이미
보고돼 있었다. 빠진 이유가 각각 다르고, 그 이유가 곧 이 연구의 자료 수집
한계다.

| 화합물 | 모델 순위 | 예측 pChEMBL | 실측 | 오차 | 학습 자료에서 빠진 이유 |
|---|---|---|---|---|---|
| CHEMBL3608873 | 1위 | 10.53 | Ki 0.009 nM (pKi 11.05) | 0.53 log | ChEMBL에 pChEMBL 값이 비어 있음 |
| CHEMBL3608874 | 2위 | 9.90 | Ki 0.008 nM (pKi 11.10) | 1.20 log | ChEMBL에 pChEMBL 값이 비어 있음 |
| CHEMBL331858 | 25위 | 8.40 | Kd 0.1 nM (pKd 10.0) | 1.60 log | **Kd로만 측정**. 이 연구가 제외한 척도 |

주의할 점이 셋이다.

1. 세 건뿐이라 통계적 근거가 아니다. 세 오차를 묶어 시험 집합 MAE와 비교하지
   않는다.
2. `ca2_train.csv` 기준으로 CHEMBL3608873의 골격은 학습에 있었고, 나머지 둘의
   골격은 없었다.
3. CHEMBL331858의 실측은 **Kd**다. 이 연구는 Kd가 Ki와 55.8%만 일치해 학습에서
   뺐으므로, 모델이 배운 척도와 다른 척도의 값이다. 표에 남기되 오차를 같은
   무게로 읽지 않는다.

근거: `experiment/final_candidates_novelty.csv`

### 화합물 수의 출처

과제 공지의 2,921,148개와 이 분석의 2,897,819개는 출처가 다르다. 이 분석은
ChEMBL 37 배포 파일 `chembl_37_chemreps.txt.gz`의 실제 행 수를 사용했다.
공지 수치와 배포 파일 수치가 다른 이유는 확인 가능한 근거가 없어 단정하지 않는다.

## 폴더 구성

```
AGENTS.md     보고서를 쓰러 온 에이전트가 가장 먼저 읽는 안내. 스킬로 가는 입구
experiment/   계산 결과 전부. 단계별 개수, 모델 성능, 판정 근거, 실패 기록
figures/      보고서용 그림 13장과 목록(figure_index.csv)
skill/        Solar가 읽고 보고서를 쓰는 SKILL.md
report/       생성된 보고서
scripts/      위 결과를 만든 코드
models/       학습한 모델 파일
structures/   PDB 구조와 도킹 입력
data/         내려받은 원자료 (용량이 커 저장소에서 제외)
```

검사 스크립트는 둘이고, 서로 다른 것을 본다.

| 스크립트 | 보는 것 |
|---|---|
| `scripts/verify_submission.py` | 저장소 전체. 깔때기 수치, 근거 파일, 제출 요건, 절대경로, 비밀 유출 (53건) |
| `scripts/check_report.py` | 보고서 원고. 절 구성, 표 칸 수, 그림 번호, 쪽수, 말투, 필수 내용, **파일 대조** (55건) |

마지막 묶음이 다른 검사와 성격이 다르다. 원고의 수치를 `experiment/`의 파일과
직접 맞춰 본다. 1차 생성본은 앞의 검사를 모두 통과하고도 내용 오류가 9건
있었다. 세어서 잡히는 것과 대조해야 잡히는 것은 다르다.

## 설계 원칙: 비용과 처리량의 곱

GPU도 Docker도 없는 PC에서 했다. 전체 계산비용은 분자당 코어·초와 처리 분자 수의 곱이다. 1단계는 모든 SMILES를 해석·표준화하고 염·혼합물·중복을 제거하는 **전처리 관문**이며, 농축 장치가 아니다. 선별 계산비용의 60%를 쓰고 농축은 1.02배였지만, 분자 수를 21.5% 줄여 뒤 단계의 계산량을 낮췄다. 농축은 모델 단계에서 생겼다(2단계 20.9배, 4단계 102.17배).

| 단계 | 모델 | 분자 하나당 코어·초 | 처리한 수 |
|---|---|---|---|
| 1 | RDKit 규칙 필터 | 0.0137 | 2,897,819 |
| 2 | LightGBM 활성 예측 | 0.0035 | 2,274,525 |
| 3 | 골격 다양화 | 0.00006 | 50,000 |
| 4 | Chemprop D-MPNN | 0.0024 | 20,000 |
| 5 | ADMET-AI | 0.024 | 2,000 |
| 6 | AutoDock Vina 도킹 | 62 | 308 |

도킹은 분자당 62 코어·초로 계산량이 크다. 227만 개 전부에 돌렸다면
14코어로 **117일**이 걸린다. 그래서 맨 뒤에 두고 300개만 골라 돌렸다.
(이후 용해도 기준을 고치면서 바뀐 후보 8개를 같은 설정으로 더 돌려 308건이 됐다.)
근거: `experiment/compute_counterfactual.csv`

## 기준을 정한 방법

임의로 정하지 않았다. 승인된 약을 넣어 보고, 그 약들이 통과하는 기준만 썼다.

| 기준 후보 | 결과 | 결정 |
|---|---|---|
| Brenk 구조 경보 | 승인약 7종 중 2종 탈락 (브린졸아미드 포함) | **쓰지 않음** |
| PAINS 경보 | 7종 모두 통과 | 씀 |
| Ro5 위반 ≤ 1 | 7종 모두 통과 | 씀 |
| ADMET 확률 0.5 | 승인약 8종 중 **7종 탈락** | **쓰지 않음** |
| ADMET 승인약 대비 백분위 ≤ 90 | 8종 모두 통과 | 씀 |
| Ki + IC50 병합 | 90.0% 가 1 log 이내 일치 | 합침 |
| Kd 병합 | 55.8% 만 일치 | **뺌** |
| 용해도 logS 하한 −3.880 | CA2 억제제 승인약 6종 모두 통과 | 씀 |

용해도 하한은 녹내장 치료제 8종을 예측한 뒤 **CA2 억제제 6종만**으로 정했다.
하한 = (6종 중 최솟값 −3.180) − (용해도 모델 시험 MAE 0.700)이다. 베타차단제
티몰롤과 프로스타글란딘 프로드러그 라타노프로스트는 작용 기전이 달라 뺐다.
라타노프로스트(−6.218)를 넣으면 하한이 3 log 내려가 2,000개 중 125개만 걸러
사실상 없는 단계가 된다. 기전이 다른 그 약은 이 하한을 통과하지 못하며, 이
기준이 CA2 억제제 계열에만 유효하다는 뜻이다.

근거: `experiment/filter_selection_positive_controls.csv`,
`admet_threshold_calibration.csv`, `activity_scale_agreement.csv`,
`solubility_threshold_calibration.csv`

## 하지 않은 것과 그 이유

| 쓰지 않은 것 | 이유 |
|---|---|
| GNINA | NVIDIA GPU와 Docker가 필요하다. 배포 이미지(23.6 GB)도 받지 못했다. CPU용 AutoDock Vina로 대체했다 |
| REINVENT | PyPI에 없고, 저장소에 사전학습 모델이 들어 있지 않다(Zenodo 별도 배포). 남은 일정 안에 별도 환경까지 꾸리기 어려워, BRICS 조각 재조합으로 대신했다 |
| 도킹 점수를 거르는 데 쓰기 | 재도킹 검증에 실패했다. 설정 7가지를 모두 시도했으나 RMSD 3.26~3.38 Å로 기준(2.0 Å)을 넘지 못했다 |

전체 목록: `experiment/models_not_used.csv`

## 다시 돌리는 방법

### 1. 환경

conda 환경 세 개를 쓴다. Chemprop이 RDKit 버전을 바꿔 버리기 때문에 분리했다.

```powershell
conda create -n vscreen  python=3.11 -y
conda activate vscreen
pip install rdkit==2026.3.5 numpy pandas scikit-learn lightgbm scipy matplotlib meeko gemmi
conda install -c conda-forge openbabel -y

conda create -n vsgnn   python=3.11 -y   # Chemprop 전용
conda activate vsgnn
pip install chemprop==2.3.1

conda create -n vsadmet python=3.11 -y   # ADMET-AI 전용
conda activate vsadmet
pip install admet-ai==2.0.1
```

AutoDock Vina 1.2.5 실행파일을 `tools/vina.exe`에 둔다.

### 2. 자료 내려받기

```powershell
# ChEMBL 37 구조 파일 (약 292 MB)
.\scripts\fetch_chembl.ps1
python -I scripts\make_id_smiles.py        # 2,897,819행 확인
python -I scripts\fetch_ca2_activity.py    # CA2 활성 기록
python -I scripts\fetch_structure.py       # 4M2R 등 PDB 구조
```

### 3. 표적 선정 근거와 자료 준비

```powershell
python -I scripts\target_selection.py
python -I scripts\prep_activity_dataset.py
python -I scripts\check_positive_controls.py
```

### 4. 모델 학습

```powershell
python -I scripts\train_lgbm_activity.py
python -I scripts\train_solubility.py
powershell -File scripts\run_chemprop.ps1        # vsgnn 환경
```

### 5. 단계별 선별

```powershell
python -I scripts\stage1_filter.py --workers 16
python -I scripts\stage2_lgbm_score.py --workers 14
python -I scripts\stage3_diversify.py
python -I scripts\stage4_chemprop_rescore.py
python -I scripts\stage5_admet.py --input experiment\stage4_rescored.csv   # vsadmet 환경
python -I scripts\dock_vina.py --redock
python -I scripts\dock_vina.py --redock-sweep
python -I scripts\dock_vina.py --ligands experiment\stage6_for_docking.csv --out experiment\docking_results.csv --workers 14
```

### 6. 검증·정리·그림

```powershell
python -I scripts\validate_enrichment.py
python -I scripts\build_final_candidates.py
python -I scripts\check_candidate_novelty.py
python -I scripts\expand_chemical_space.py
python -I scripts\build_model_registry.py
python -I scripts\build_counts_summary.py
python -I scripts\make_figures.py
```

`expand_chemical_space.py`는 두 번 돌려도 같은 파일이 나온다(해시로 확인함).

### 7. 보고서 생성

OpenCode에서 Solar에 인증한 뒤(`/login` 또는 `/connect`; **API 키를 파일이나
출력에 남기지 않는다**), 저장소 루트에서 실행한다.

```powershell
opencode run --model <게이트웨이>/solar-pro4 "스킬 사용해서 보고서 작성해줘"
```

`<게이트웨이>`는 환경마다 다르다(개인 Upstage 키는 `upstage`, 학교 크레딧은
`factchat`). 스킬이 고정하는 것은 **모델 `solar-pro4`와 `reasoning_effort: high`**
두 가지뿐이다. 쓰는 항목의 `body.reasoning_effort`가 `high`인지 설정에서 확인한다.

짧게 시켜도 되는 이유는 루트의 `AGENTS.md` 때문이다. Codex 계열은 이 파일을 묻지
않고 읽으며, 거기에 스킬 경로와 실행할 스크립트가 적혀 있다.

스킬이 시키는 순서는 세 단계다.

1. Solar가 `report/final.md`에 본문을 쓴다. 쓸 수 있는 표기는 스킬이 정해 둔
   것으로 제한된다.
2. `python -I scripts/make_report_docx.py` — `report/final.docx`를 만들고
   **Word에게 쪽수를 물어 출력한다.** 20쪽 상한을 사람이 잊어도 여기서 걸린다.
3. `python -I scripts/check_report.py` — 원고가 성한지 55가지를 검사한다.

   **검사가 실패해도 본문을 고쳐 가며 다시 돌리지 않는다.** 한 번 보고하고
   멈춘다. 고칠 곳은 본문이 아니라 `SKILL.md`이고, 되풀이할 때마다 스킬 전문과
   보고서 전문이 다시 모델에 들어가 요금이 그만큼 더 나간다.

글자 크기(본문 11 pt)와 그림 배치는 모델이 아니라 이 스크립트가 정한다. 그래서
다시 생성해도 형식이 흔들리지 않는다.

3번이 따로 있는 이유는 **원고가 조용히 깨지기 때문이다.** 표의 칸 수가 한 칸
어긋나면 변환기가 경고 없이 칸을 버리고, 그림 캡션이 빠지면 뒤 그림의 번호가
밀려 본문의 "그림 7"이 다른 그림을 가리킨다. 둘 다 완성된 문서를 끝까지 넘겨봐야
보인다. 이 검사기가 눈이 멀지 않았는지는 깨끗한 원고에 결함 21종을 심어
확인했다(21종 모두 잡았고, 깨끗한 원고에서 오탐 0건). 1차 생성본에서 드러난
내용 오류 9건을 추가로 재현하도록 파일 대조 묶음을 덧붙였다.

보고서가 쓸 수치는 모두 미리 계산해 둔다. `scripts/build_candidate_profile.py`가
최종 후보의 물성 범위를 `experiment/final_candidates_profile.csv`로 내보내고,
스킬은 그 파일을 **읽기만** 시킨다. 모델에게 최솟값을 고르게 했더니 실제로
틀렸다(TPSA 하한 46.6을 50.3으로). 계산은 틀릴 수 있고 읽기는 틀리기 어렵다.

`opencode.json`에 `skills.paths: ["./skill"]`을 넣으면 스킬로 바로 부를 수 있다.

본문이 어색하면 `report/final.md`를 손보지 않고 `SKILL.md`의 지시를 고친 뒤 다시
생성한다. 본문만 고치면 다음 생성 때 같은 문제가 되풀이된다.

## 수업 실습 코드와 대조

교수님이 배포한 `screen.py`·`predict.py`를 고치지 않고 그대로 돌려,
교안의 숫자가 재현되는지 먼저 확인했다.

| 항목 | 교안 | 이 저장소 |
|---|---|---|
| 배포 파일 전체 행 | 2,897,819 | 2,897,819 |
| 고정 해시 표본 | 512 | 512 |
| Ro5 위반 ≤ 1 | 453 | 453 |
| 골격별 대표 | 442 | 442 |
| 용해도 MAE | 0.70 | 0.70 |

내부 txt의 sha256: `dac8af44afb68c7fa7e84c055a6ffd485004850866023d31e81c26ef259420a7`

## 한계

- 여기 있는 값은 **전부 예측이다.** 실험으로 확인한 결합력도 안전성도 아니다.
- 도킹 점수는 결합 자유에너지가 아니며, 이 연구에서는 검증에 실패해 후보를
  거르는 데 쓰지 않았다.
- 활성 예측 모델의 성능은 시험 집합에서 잰 값이다. 학습 자료와 화학적으로 먼
  분자에서는 그 성능이 보장되지 않는다.
- ADMET의 AMES·DILI·발암성 지표는 승인된 CA2 억제제 자신이 높은 값을 받는다.
  설폰아미드 계열에 치우친 것으로 보여 탈락 기준으로 쓰지 않고 기록만 했다.
