# report/

최종 보고서가 들어가는 폴더다.

| 파일 | 설명 |
|---|---|
| `final.md` | Solar가 쓴 보고서 본문 (마크다운) |
| `final.docx` | 위 본문을 `scripts/make_report_docx.py`로 변환한 제출본. 본문 11 pt 고정 |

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
