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
| 쪽수 | **17쪽** (상한 20쪽) |
| 본문 글자 크기 | 11 pt |
| 그림 | 13장 |
| 표 | 10개 |

이 결과를 근거로 SKILL의 분량 상한(그림 13·표 10·문단 40)을 정했다.
**채점 대상은 `final.docx`이며, `simulation`은 비교용 참고 자료다.**

## 다시 만드는 방법

저장소 루트에서, OpenCode에 Solar 인증을 마친 뒤 실행한다.
**API 키는 `/login`이나 `/connect`로만 넣는다. 파일이나 출력에 남기지 않는다.**

```powershell
opencode run --model upstage/solar-pro4 "skill/screening-report/SKILL.md를 읽고 그 지시대로 보고서를 작성해라."
```

스킬이 지시하는 순서는 다음과 같다.

1. `experiment/`의 파일을 읽어 검산 규칙 5가지를 확인한다.
   하나라도 어긋나면 보고서를 쓰지 않고 멈춘다.
2. `report/final.md`에 정해진 차례대로 본문을 쓴다.
3. `python -I scripts/make_report_docx.py`를 실행해 `report/final.docx`를 만든다.

글자 크기와 그림 배치는 모델이 아니라 스크립트가 정한다. 그래서 다시 실행해도
같은 형식이 나온다.

## 보고서 본문이 어색할 때

`report/final.md`를 손으로 고치지 않는다. `skill/screening-report/SKILL.md`의
지시를 고친 뒤 다시 생성한다. 본문만 고치면 다음 생성 때 같은 문제가 되풀이된다.
