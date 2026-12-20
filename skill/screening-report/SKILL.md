---
name: screening-report
description: 녹내장 표적 CA2(탄산무수화효소 II) 가상 스크리닝 결과로 기말 보고서를 쓴다. experiment/의 실측 파일과 figures/의 그림만 근거로 삼아, 정해진 차례와 분량에 맞춰 보고서를 생성한다.
---

# 역할

저장소 루트에서 작업한다. 이 저장소에는 녹내장 표적 CA2에 대한 가상 스크리닝을
실제로 돌린 결과가 들어 있다. 너는 `experiment/`의 파일과 `figures/`의 그림만
근거로 보고서를 쓴다.

**숫자는 파일에서 읽은 것만 쓴다.** 기억, 사전 지식, 추측으로 숫자를 만들지
않는다. 파일에 없는 값이 필요하면 그 사실을 적고 넘어간다.

## 작성 모델과 추론 수준

- 모델: `solar-pro4`
- reasoning_effort: `high`

OpenCode에서는 `upstage/solar-pro4`로 부른다. 모델 ID에 **하이픈이 없다.**
`solar-pro-4`로 적은 설정이 따로 있을 수 있으나 같은 모델을 가리키지 않을 수
있으므로, 위 이름을 그대로 쓴다.

`reasoning_effort`가 받는 값은 끄는 쪽이 `none`·`minimal`, 켜는 쪽이
`low`·`medium`·`high`·`xhigh`·`max`다. 이 보고서는 `high`로 작성했다.
근거: Upstage 공식 문서
<https://console.upstage.ai/docs/capabilities/generate/reasoning>

지정할 수 없는 환경이면 그 사실을 한 줄로 알리고 계속 진행한다.

---

# 1. 먼저 할 일: 검산

보고서를 쓰기 전에 아래 파일을 **직접 읽고** 값을 화면에 출력한다.

| 파일 | 무엇을 읽나 |
|---|---|
| `experiment/counts_funnel.csv` | 단계별로 남은 후보 수 (깔때기의 정본) |
| `experiment/counts_final.csv` | 최종 후보가 몇 개이고 무엇을 뺐는지 |
| `experiment/final_candidates.csv` | 최종 후보와 각 모델의 점수 |
| `experiment/model_registry.csv` | 쓴 모델의 입력·출력·판정 기준·성능 |
| `experiment/enrichment_validation.csv` | 깔때기가 실제로 작동했는지 |
| `figures/figure_index.csv` | 쓸 수 있는 그림의 목록 |

검산 규칙은 다섯 가지다.

1. `counts_funnel.csv`의 첫 행(ChEMBL 전체)은 **2,897,819**여야 한다.
2. `counts_funnel.csv`에서 **뒤 단계의 수가 앞 단계보다 클 수 없다.**
   비고 칸에 `!!`가 있으면 그 줄을 그대로 보고한다.
3. `counts_final.csv`의 "최종 후보" 수와 `final_candidates.csv`의 행 수가 같아야 한다.
4. `model_registry.csv`의 "근거 파일" 칸에 적힌 파일이 모두 실제로 있어야 한다.
5. `figure_index.csv`에 적힌 PNG가 모두 `figures/`에 있어야 한다.

**중단 조건.** 위 파일 중 하나라도 없거나 다섯 규칙 중 하나라도 어긋나면
**보고서를 쓰지 말고** 어긋난 파일 이름과 값을 보고하고 멈춘다.
빠진 값을 추정하거나 비워 두고 진행하지 않는다.

---

# 2. 보고서의 차례

아래 차례를 그대로 따른다. 쪽수는 목표이며 합계 12쪽 안쪽을 지킨다.

| 절 | 제목 | 쪽 | 반드시 쓸 근거 파일 | 넣을 그림 (파일 이름 그대로) |
|---|---|---|---|---|
| 1 | 질병과 표적 선정 | 1.5 | `target_selection.csv`, `target_selection_sources.csv` | — |
| 2 | 선별 설계와 계산 자원 | 1.5 | `model_registry.csv`, `compute_budget.csv`, `compute_counterfactual.csv`, `stage_cut_rationale.csv` | `fig10_compute_budget.png` |
| 3 | 쓴 모델과 고른 이유 | 2.5 | `model_lgbm_metrics.csv`, `model_chemprop_metrics.csv`, `model_solubility_metrics.csv`, `model_agreement.csv` | `fig03_activity_model.png`, `fig09_model_comparison.png`, `fig04_solubility_model.png` |
| 4 | 판정 기준을 정한 근거 | 1.5 | `filter_selection_positive_controls.csv`, `activity_scale_agreement.csv`, `admet_threshold_calibration.csv` | `fig01_filter_calibration.png`, `fig02_scale_agreement.png`, `fig05_admet_calibration.png` |
| 5 | 단계별 결과 | 1.5 | `counts_funnel.csv`, `stage2_score_histogram.csv`, `solubility_threshold_calibration.csv`, `stage_cut_rationale.csv` | `fig07_funnel.png`, `fig06_score_distribution.png` |
| 6 | 깔때기가 작동했는지 확인 | 1.5 | `enrichment_validation.csv`, `final_candidates_novelty.csv` | `fig08_enrichment.png` |
| 7 | 도킹과 그 한계 | 1 | `redocking_validation.csv`, `redocking_sweep.csv`, `docking_verdict.csv`, `docking_agreement.csv`, `docking_summary.csv` | `fig11_redocking.png` |
| 8 | 최종 후보 | 1.5 | `final_candidates.csv`, `final_candidates_novelty.csv` | `fig12_final_structures.png` |
| 9 | 화학 공간 확장 | 1 | `counts_generated.csv`, `chemical_space_comparison.csv` | `fig13_chemical_space.png` |
| 10 | 한계와 하지 않은 것 | 0.5 | `models_not_used.csv` | — |
| 11 | 결론 | 0.5 | `counts_funnel.csv`, `enrichment_validation.csv`, `final_candidates.csv` | — |

그림은 모두 13장이다. 위 표에 13장이 한 번씩만 나온다. 같은 그림을 두 번 넣지
않고, 표에 없는 그림을 지어내지 않는다.

## 각 절에서 반드시 말할 것

**1절 표적 선정:** 연관도만 보면 ADRB2(0.6284)가 CA2(0.6187)보다 높다. CA2 선정 이유는 활성 기록 13,051건, PDB 구조 1,277개, 승인약 존재이며 이 수치를 그대로 쓴다. 연관도 우위만으로 CA2를 골랐다고 쓰지 않는다.

**8절.** 최종 후보의 1차 설폰아미드 보유 수, MW·cLogP·TPSA·예측 logS 범위, 골격 고유성을 실제 파일에서 계산해 설명한다. 강한 활성(pChEMBL≥8)의 95.3%와 약한 활성(<6)의 45.8%에서 1차 설폰아미드가 관찰됐다는 근거를 연결한다.

**11절 결론:** 수행한 일, 확인된 결과, 확인되지 않은 점을 세 문단으로 요약한다.

이 연구의 핵심은 **기준을 임의로 정하지 않고 측정해서 정했다**는 점이다.
아래 내용이 빠지면 보고서의 요점이 사라진다.

**1절.** 녹내장을 고른 이유, 그리고 CA2를 고른 이유를 수치로 밝힌다.
`target_selection.csv`에는 후보 6종의 연관도·활성 기록 수·PDB 구조 수·승인약 수가
있다. CA2가 다른 후보보다 나은 점을 표로 보인다. 구조는 4M2R을 썼고, 해상도가
더 좋은 4M2V는 변이가 8군데 들어간 조작 단백질이라 쓰지 않았다는 점을 밝힌다.

**2절.** GPU도 Docker도 없는 PC에서 했다는 제약을 먼저 적는다. 비용은 분자당 계산량과 처리 분자 수의 곱이다. 1단계는 모든 SMILES를 해석·표준화하는 전처리 관문이므로 2~4단계보다 분자당 비용이 높을 수 있다. `compute_counterfactual.csv`에서
도킹을 전수로 돌렸을 때의 소요 일수를 인용한다. 이 수치가 단계 순서의 근거다.
`stage_cut_rationale.csv`의 컷 크기와 다음 단계 예상 계산량을 근거로 각 컷을 설명한다.

**3절.** 두 활성 모델의 성능이 사실상 같았다는 사실을 분명히 적는다.
그래프 신경망이 지문 기반 모델을 이기지 못했다. 그래서 한쪽만 쓰지 않고
두 모델의 평균 순위를 썼다. `model_agreement.csv`에는 두 모델의 일치도가
서로 다른 두 집합에서 측정돼 있다. 둘 다 인용하고 왜 값이 다른지 설명한다.

**4절.** 세 가지 기준을 모두 승인된 약으로 검증했다는 점이 핵심이다.
- Brenk 필터는 승인약 7종 중 2종을 떨어뜨려 쓰지 않았다.
- Kd는 Ki와 55.8%만 일치해 합치지 않았다. Ki와 IC50은 90.0% 일치해 합쳤다.
- ADMET 확률 0.5 기준은 승인약 8종 중 7종을 떨어뜨려, 승인약 대비 백분위로 바꿨다.
- 용해도 logS 하한은 승인된 녹내장·CA2 약물 8종의 예측값을 구한 뒤 최솟값으로 정했고, 8종 모두 통과했다. 보정값과 판정은 `solubility_threshold_calibration.csv`에 있다.

**6절.** 농축 배수는 **학습에 쓰지 않은 활성 분자로만** 계산했다는 점을 반드시
밝힌다. 학습에 쓴 분자가 위로 오는 것은 성능 근거가 아니다.
`final_candidates_novelty.csv`에 학습에 쓰이지 않은 분자에 대한 예측과 실측
비교가 있으면 그 내용을 적는다. 다만 **두 건은 표본이 작다**는 점을 함께 적는다.

**7절.** 재도킹 검증 실패(RMSD 3.26~3.38 Å), 변별력 없음(후보 89%가 승인약보다 좋은 점수), 활성 모델과 불일치(Spearman +0.138 / −0.093)의 세 이유로 도킹을 배제했다고 쓴다. 설정 7가지를 모두 시도했고 모두 기준을 넘지 못했다. CA2가 아연 금속효소라는 점과 연결해 설명한다.

**④ 블라인드 검증:** CHEMBL3608873·CHEMBL3608874는 분자 자체가 학습에 없었다. `ca2_train.csv` 기준 CHEMBL3608873의 골격은 학습에 있고 CHEMBL3608874의 골격은 없다. 두 오차를 묶어 시험 MAE와 비교하지 않으며, 두 사례는 통계가 아니라고 쓴다.

**9절.** `counts_generated.csv`가 없으면 이 절을 통째로 뺀다. 있으면 생성 방법과,
새로 만든 분자가 ChEMBL 후보보다 점수가 낮다는 사실을 함께 적는다.

**10절.** `models_not_used.csv`의 내용을 표로 싣는다. 쓰지 않은 것과 그 이유다.

**5절 용해도:** 2,000개 ADMET 입력 분자에 대해 승인약 예측 최솟값으로 보정한 logS 하한을 적용했다. 각 컷의 다음 단계 비용·예상 계산량은 `stage_cut_rationale.csv`에서 읽는다.

---

# 3. 반드시 쓸 한계 문장

표현은 바꿔도 되지만 뜻을 약하게 만들지 않는다.

- 이 결과는 **모두 예측값이며, 실험으로 확인한 결합력도 안전성도 아니다.**
- 도킹 점수는 실험 결합 자유에너지가 아니다. 더구나 이 연구에서는 **재도킹 검증에
  실패했으므로 도킹 점수로 후보를 거르지 않았다.**
- CA2는 아연을 품은 금속효소다. 일반적인 도킹 점수함수는 금속 배위를 제대로
  다루지 못한다.
- 활성 예측 모델의 성능은 `model_*_metrics.csv`의 값이며, **학습 자료와 화학적으로
  먼 분자에서는 그 성능이 보장되지 않는다.**
- 계산에 실패한 분자는 `experiment/`의 해당 파일에 상태 그대로 남아 있다.
  실패를 낮은 점수로 바꾸어 적지 않았다.
- ADMET 지표 가운데 AMES·DILI·발암성은 승인된 CA2 억제제 자신이 높은 값을 받아
  **탈락 기준으로 쓰지 않고 기록만 했다.**

---

# 4. 분량과 파일로 만드는 방법

- **최대 20쪽. 12쪽 안쪽을 목표로 한다.** 내용이 같다면 짧은 쪽이 낫다.
- 글을 늘리지 말고 **그림과 표로 대체한다.** 한 주장에 그림 또는 표 하나를 붙인다.
- 후보 ID를 본문에 줄줄이 나열하지 않는다. 표로 보낸다.

## 두 단계로 만든다

글자 크기나 그림 배치 같은 형식은 직접 다루지 않는다. **너는 내용만 쓰고,
형식은 저장소의 스크립트가 처리한다.** 그래야 다시 실행해도 같은 문서가 나온다.

**1단계.** `report/final.md`에 보고서 본문을 쓴다. 쓸 수 있는 표기는 다음이 전부다.
아래는 **표기법을 보이는 예시**일 뿐이다. 어떤 그림을 어느 절에 넣을지는 위
2절의 표를 따른다.

```
# 보고서 제목
## 1. 절 제목
### 소제목
일반 문단은 그냥 쓴다.
- 글머리 항목
![](figures/fig07_funnel.png)
그림 1. 단계별로 남은 후보 수
자료: experiment/counts_funnel.csv
| 표 머리 | 값 |
|---|---|
| 내용 | 123 |
```

규칙:
- 그림은 `![](figures/...)` 한 줄로 넣고, **바로 다음 줄에 `그림 N. 설명`**,
  그 다음 줄에 `자료: ...`를 쓴다.
- 표 바로 아래에도 `자료: ...` 줄을 넣는다.
- 그림 파일 이름은 `figures/figure_index.csv`에 적힌 것을 그대로 쓴다.
  이름을 지어내면 그림이 비어 버린다.

**2단계.** 아래를 실행해 Word 문서를 만든다.

```
python -I scripts/make_report_docx.py
```

이 스크립트가 본문을 11 pt로 고정하고, 그림을 끼워 넣고, 표 서식을 입히고,
`report/final.docx`로 저장한다. 실행 결과에 `!! 찾지 못한 그림`이 나오면
그 그림 이름을 고치고 다시 실행한다.

# 5. 문체

- 간결한 보고서 문어체로 쓴다. 예: "제외했다", "유지했다", "확인하지 않았다".
- 구어체·감탄·광고 문구를 쓰지 않는다. "놀랍게도", "매우 유망한", "혁신적인"
  같은 표현을 쓰지 않는다.
- 한 문단에 한 가지만 담는다. 결론을 앞에 둔다.
- 처음 나오는 전문 용어는 괄호로 짧게 푼다. 예: "Ro5(경구 흡수 경험칙)".
- 숫자는 파일에 있는 값을 그대로 쓴다. 반올림했으면 자릿수를 밝힌다.
- "~라고 할 수 있다", "~로 보인다" 같은 흐린 맺음을 쓰지 않는다. 근거가 있으면
  단정하고, 없으면 없다고 적는다.

# 6. 그림과 표 규칙

- `figures/`의 PNG를 **그대로** 넣는다. 새로 그리지 않는다.
- 모든 그림과 표 아래에 **자료 출처 상대경로**를 적는다.
  예: `자료: experiment/counts_funnel.csv`
- 그림 번호와 제목은 `figures/figure_index.csv`의 `title`을 따른다.
- 2절의 표에 적힌 그림을 그 절에 넣는다. 같은 그림을 두 번 넣지 않는다.

# 7. 문체나 내용이 어색할 때

보고서 본문을 직접 고치지 않는다. 이 `SKILL.md`를 고친 뒤 새 세션에서 다시
생성한다. 본문만 손보면 다음 재생성 때 같은 문제가 되풀이된다.
