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
| 총 계산량 | 34.1 코어·시간 | `experiment/compute_budget.csv` |

### 도킹을 거르는 데 쓰지 않은 이유

도킹은 흔히 쓰는 방법이라 일단 돌려 봤다. 300개를 돌렸고 279개가 성공했다.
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

모델이 227만 개 중 **1위와 3위**로 올린 두 분자는, 학습 자료에 들어 있지 않았는데
ChEMBL에 CA2 저해 활성이 이미 보고돼 있었다. 학습 자료는 pChEMBL 값이 있는
기록만 모았고, 이 두 분자는 그 값이 비어 있어 빠졌기 때문이다.

| 화합물 | 모델 순위 | 예측 pChEMBL | 실측 | 오차 |
|---|---|---|---|---|
| CHEMBL3608873 | 1위 | 10.53 | Ki 0.009 nM (pKi 11.05) | 0.53 log |
| CHEMBL3608874 | 3위 | 9.90 | Ki 0.008 nM (pKi 11.10) | 1.20 log |

두 건뿐이라 통계적 근거가 아니다. `ca2_train.csv`의 실제 분할 기준으로 CHEMBL3608873의
골격은 학습에 있었고 CHEMBL3608874의 골격은 없었다. 따라서 두 오차를 묶어 처음 보는
골격 시험 집합 MAE와 직접 비교하지 않는다. 근거:
`experiment/final_candidates_novelty.csv`

### 화합물 수의 출처

과제 공지의 2,921,148개와 이 분석의 2,897,819개는 출처가 다르다. 이 분석은
ChEMBL 37 배포 파일 `chembl_37_chemreps.txt.gz`의 실제 행 수를 사용했다.
공지 수치와 배포 파일 수치가 다른 이유는 확인 가능한 근거가 없어 단정하지 않는다.

## 폴더 구성

```
experiment/   계산 결과 전부. 단계별 개수, 모델 성능, 판정 근거, 실패 기록
figures/      보고서용 그림 13장과 목록(figure_index.csv)
skill/        Solar가 읽고 보고서를 쓰는 SKILL.md
report/       생성된 보고서
scripts/      위 결과를 만든 코드
models/       학습한 모델 파일
structures/   PDB 구조와 도킹 입력
data/         내려받은 원자료 (용량이 커 저장소에서 제외)
```

## 설계 원칙: 비용과 처리량의 곱

GPU도 Docker도 없는 PC에서 했다. 전체 계산비용은 분자당 코어·초와 처리 분자 수의 곱이다. 1단계는 모든 SMILES를 해석·표준화하고 염·혼합물·중복을 제거하는 **전처리 관문**이며, 농축 장치가 아니다. 선별 계산비용의 60%를 쓰고 농축은 1.02배였지만, 분자 수를 21.5% 줄여 뒤 단계의 계산량을 낮췄다. 농축은 모델 단계에서 생겼다(2단계 20.9배, 4단계 102.17배).

| 단계 | 모델 | 분자 하나당 코어·초 | 처리한 수 |
|---|---|---|---|
| 1 | RDKit 규칙 필터 | 0.0137 | 2,897,819 |
| 2 | LightGBM 활성 예측 | 0.0035 | 2,274,525 |
| 3 | 골격 다양화 | 0.00006 | 50,000 |
| 4 | Chemprop D-MPNN | 0.0024 | 20,000 |
| 5 | ADMET-AI | 0.024 | 2,000 |
| 6 | AutoDock Vina 도킹 | 62 | 300 |

도킹은 분자당 62 코어·초로 계산량이 크다. 227만 개 전부에 돌렸다면
14코어로 **117일**이 걸린다. 그래서 맨 뒤에 두고 300개만 돌렸다.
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

근거: `experiment/filter_selection_positive_controls.csv`,
`admet_threshold_calibration.csv`, `activity_scale_agreement.csv`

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
opencode run --model upstage/solar-pro4 "skill/screening-report/SKILL.md를 읽고 그 지시대로 보고서를 작성해라."
```

스킬이 시키는 순서는 두 단계다.

1. Solar가 `report/final.md`에 본문을 쓴다. 쓸 수 있는 표기는 스킬이 정해 둔
   것으로 제한된다.
2. `python -I scripts/make_report_docx.py`를 실행해 `report/final.docx`를 만든다.

글자 크기(본문 11 pt)와 그림 배치는 모델이 아니라 이 스크립트가 정한다. 그래서
다시 생성해도 형식이 흔들리지 않는다.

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
