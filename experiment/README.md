# experiment/

보고서에 들어가는 모든 숫자의 출처다. 실패한 계산과 쓰지 않기로 한 것도
그대로 남겼다.

과제 공지의 2,921,148개와 이 분석의 2,897,819개는 출처가 다르다. 이 분석은
ChEMBL 37 배포 파일 `chembl_37_chemreps.txt.gz`의 행 수를 사용했다. 두 수치가
다른 이유는 확인 가능한 근거가 없어 단정하지 않는다.

## 어디서부터 읽나

처음 본다면 이 네 개만 봐도 전체가 잡힌다.

| 파일 | 무엇을 말하나 |
|---|---|
| `counts_funnel.csv` | 290만 개가 30개가 되기까지 단계별로 남은 수 |
| `enrichment_validation.csv` | 그 과정이 실제로 작동했는지 (농축 102배) |
| `model_registry.csv` | 쓴 모델 6종과 각각의 판정 기준·성능·고른 이유 |
| `final_candidates.csv` | 최종 후보 30개와 근거가 된 모든 예측값 |

## 표적과 자료 준비

| 파일 | 내용 |
|---|---|
| `target_selection.csv` | 녹내장 표적 후보 6종 비교 (연관도·활성 기록 수·PDB 구조 수·승인약 수) |
| `target_selection_sources.csv` | 위 숫자를 가져온 API 주소 |
| `activity_dataset.csv` | 학습에 쓴 CA2 활성 자료 8,371개 |
| `activity_scale_agreement.csv` | Ki·IC50·Kd가 서로 얼마나 일치하는지. Kd를 뺀 근거 |
| `activity_split_summary.csv` | 골격 기준 학습/검증/시험 분할. 골격 겹침 0 |
| `solubility_threshold_calibration.csv` | 승인약 8종 예측값에서 정한 용해도 하한과 통과 여부 |
| `stage_cut_rationale.csv` | 단계 컷과 다음 단계 측정 비용으로 계산한 예상량 |

## 판정 기준을 정한 근거

| 파일 | 내용 |
|---|---|
| `filter_selection_positive_controls.csv` | 승인된 CA2 억제제 7종에 Ro5·PAINS·Brenk를 각각 적용한 결과. Brenk를 버린 근거 |
| `admet_threshold_calibration.csv` | 승인약 8종에 ADMET 기준 두 가지를 적용한 결과. 확률 0.5를 버린 근거 |
| `admet_endpoint_selection.csv` | ADMET 지표 13개를 탈락용과 기록용으로 나눈 이유 |

## 모델 성능

| 파일 | 내용 |
|---|---|
| `model_lgbm_metrics.csv` / `model_lgbm_test_pred.csv` | 지문 기반 활성 모델 |
| `model_chemprop_metrics.csv` / `model_chemprop_test_pred.csv` | 그래프 신경망 활성 모델 |
| `model_solubility_metrics.csv` / `model_solubility_test_pred.csv` | 용해도 모델 (MLP vs LightGBM) |
| `model_agreement.csv` | 두 활성 모델이 얼마나 같게 보는지. 치우치지 않은 비교와 치우친 비교 둘 다 |

## 단계별 결과

| 파일 | 내용 |
|---|---|
| `counts_stage1.csv` ~ `counts_stage5.csv` | 각 단계가 남긴 개수와 판정 내역 |
| `stage1_alert_breakdown.csv` | 어떤 PAINS 규칙에 몇 개가 걸렸는지 |
| `stage1_rejected_sample.csv` | 탈락한 분자의 표본 (2,000개에 1개 비율). 왜 탈락했는지 포함 |
| `stage2_score_histogram.csv` | 227만 개 전체의 활성 점수 분포 |
| `stage3_diverse.csv` | 골격 다양화를 거친 2만 개 |
| `final_shortlist.csv` | 골격당 하나만 남긴 328개 전부. `최종 후보에 포함` 열로 마지막 컷의 앞뒤를 구분했다 |
| `stage4_rescored.csv` / `stage4_all_rescored.csv` | 두 모델의 합의 순위 |
| `stage5_admet_full.csv` | ADMET 지표 104개 원값 전부 |
| `stage5_admet_judged.csv` | 그중 판정에 쓴 지표와 탈락 사유 |

## 도킹 (거르는 데 쓰지 않았다)

| 파일 | 내용 |
|---|---|
| `redocking_validation.csv` | 브린졸아미드를 원래 자리에 다시 넣어 본 결과. **실패** (RMSD 3.38 Å) |
| `redocking_sweep.csv` | 설정 7가지를 모두 시도한 기록. 전부 실패 |
| `stage6_for_docking.csv` | 도킹한 300개 목록 |
| `docking_results.csv` | 도킹 점수. `status` 열에 성공·실패·시간 초과가 그대로 있다 |

재도킹 검증에 실패했으므로 도킹 점수로 후보를 거르거나 순위를 매기지 않았다.
최종 후보 표에는 참고 값으로만 붙어 있다.

## 검증과 최종 결과

| 파일 | 내용 |
|---|---|
| `enrichment_validation.csv` | 단계별 농축 배수. **학습에 쓰지 않은 활성 분자로만** 계산했다 |
| `final_candidates.csv` | 최종 후보 30개 |
| `final_candidates_novelty.csv` | 후보마다 ChEMBL에 CA2 활성 기록이 있는지 다시 조회한 결과 |
| `counts_final.csv` | 최종 단계의 개수 |

## 화학 공간 확장

| 파일 | 내용 |
|---|---|
| `generated_molecules.csv` | BRICS 조각 재조합으로 새로 만든 분자 |
| `counts_generated.csv` | 생성·필터 단계별 개수 |
| `chemical_space_comparison.csv` | ChEMBL 후보와 새로 만든 분자의 비교 |

## 계산 자원

| 파일 | 내용 |
|---|---|
| `compute_budget.csv` | 단계별 실제 소요 시간과 분자 하나당 비용 |
| `compute_counterfactual.csv` | 깔때기를 쓰지 않고 전수로 돌렸다면 걸렸을 시간 |
| `models_not_used.csv` | 쓰지 않은 모델·기준과 그 이유 |

## 읽을 때 주의할 점

- 모든 값은 **예측**이다. 실험으로 확인한 결합력도 안전성도 아니다.
- 농축 배수는 학습에 쓰지 않은 활성 분자로만 계산했다. 학습에 쓴 분자가 위로
  오는 것은 성능 근거가 아니다.
- ADMET의 AMES·DILI·발암성은 승인된 CA2 억제제 자신이 높은 값을 받는다.
  그래서 탈락 기준으로 쓰지 않고 기록만 했다.
- 실패한 계산을 낮은 점수로 바꾸어 적지 않았다. `status` 열을 그대로 보면 된다.
