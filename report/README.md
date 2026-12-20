# report/

최종 보고서가 들어가는 폴더다.

| 파일 | 설명 |
|---|---|
| `final.md` | **제출본 본문.** Solar(`solar-pro4`)가 SKILL을 읽고 쓴다 |
| `final.docx` | 위 본문을 `scripts/make_report_docx.py`로 변환한 제출본. 본문 11 pt 고정 |
| `simulation.md` / `simulation.docx` | **제출본이 아니다.** SKILL을 시험하려고 사람이 먼저 같은 지시대로 써 본 예행 연습본 |

## simulation은 왜 있나

SKILL대로 쓰면 몇 쪽이 나오는지 미리 알아야 분량 지시를 정할 수 있다. 그래서
SKILL의 차례·그림 배치·필수 내용을 그대로 따라 한 번 써 보고 Word에서 쪽수를
직접 쟀다.

| 잰 것 | 값 |
|---|---|
| 쪽수 | **15쪽** (상한 20쪽) |
| 본문 글자 크기 | 11 pt |
| 그림 | 13장 |
| 표 | 10개 |

이 결과를 근거로 SKILL의 분량 상한(그림 13·표 10·문단 55·열 7)을 정했다.
**채점 대상은 `final.docx`이며, `simulation`은 비교용 참고 자료다.**

처음 쟀을 때는 17쪽이었다. 변환기가 마크다운의 줄바꿈마다 문단을 끊고 있어서
한 문단이 네댓 개로 쪼개지고, 쪼개진 줄마다 문단 여백이 붙고 있었다. 문단 수가
204개로 나왔는데 실제 본문 문단은 그 절반도 되지 않았다. 빈 줄을 만날 때까지
이어 붙이도록 고치니 97개가 되고 **15쪽**이 됐다. 같은 고침으로 두 줄에 걸친
`**굵게**` 표기가 Word 본문에 별표로 찍히던 것도 사라졌다.

## 다시 만드는 방법

저장소 루트에서, OpenCode에 Solar 인증을 마친 뒤 실행한다.
**API 키는 `/login`이나 `/connect`로만 넣는다. 파일이나 출력에 남기지 않는다.**

```powershell
opencode run --model <게이트웨이>/solar-pro4 "스킬 사용해서 보고서 작성해줘"
```

`<게이트웨이>`는 환경마다 다르다(개인 Upstage 키는 `upstage`, 학교 크레딧은
`factchat`). 스킬이 고정하는 것은 **모델 `solar-pro4`와 `reasoning_effort: high`**
두 가지이며, 쓰는 항목의 `body.reasoning_effort`가 `high`인지 설정에서 확인한다.

모델은 루트의 `AGENTS.md`를 먼저 읽고 스킬을 찾아간다. 그래서 위처럼 짧게 시켜도
된다. 스킬이 지시하는 순서는 다음과 같다.

1. `experiment/`의 파일을 읽어 검산 규칙 5가지를 확인한다.
   하나라도 어긋나면 보고서를 쓰지 않고 멈춘다.
2. `report/final.md`에 정해진 차례대로 본문을 쓴다.
3. `python -I scripts/make_report_docx.py` — `final.docx`를 만들고 쪽수를 잰다.
4. `python -I scripts/check_report.py` — 원고가 성한지 46가지를 검사한다.

글자 크기와 그림 배치는 모델이 아니라 스크립트가 정한다. 그래서 다시 실행해도
같은 형식이 나온다.

## 보고서 본문이 어색할 때

`report/final.md`를 손으로 고치지 않는다. `skill/screening-report/SKILL.md`의
지시를 고친 뒤 다시 생성한다. 본문만 고치면 다음 생성 때 같은 문제가 되풀이된다.
