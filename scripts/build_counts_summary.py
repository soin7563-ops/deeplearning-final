"""단계별 개수를 하나의 표로 모은다.

각 단계 스크립트는 자기 몫의 counts_stageN.csv를 남긴다. 거기에는 깔때기의
칸수뿐 아니라 진단용 숫자(남은 골격 수, 기학습 분자 수 등)도 섞여 있다.
그 파일들을 그대로 이어 붙이면 깔때기가 아니라 뒤죽박죽이 된다.

그래서 깔때기에 들어갈 단계를 여기에 손으로 적고, 값만 각 파일에서 찾아 온다.
아직 돌지 않은 단계는 비워 둔 채 그 사실을 적는다.

출력: experiment/counts_funnel.csv
"""
import csv, os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")

# (보고서에 쓸 이름, 출처 파일, 그 파일에서 찾을 행 이름, 무엇을 걸렀는지)
FUNNEL = [
    ("ChEMBL 전체", "counts_stage1.csv", "배포 파일 전체 행",
     "출발점. chembl_37_chemreps.txt.gz 배포본"),
    ("구조 해석·단일 분자", "counts_stage1.csv", "duplicate 제외 후",
     "해석 실패·염/혼합물·허용 원소 밖·중복 제거"),
    ("Ro5 위반 1개 이하", "counts_stage1.csv", "ro5_fail 제외 후",
     "분자량·cLogP·수소 주개/받개 기준"),
    ("PAINS 경보 없음", "counts_stage1.csv", "alert 제외 후",
     "간섭 가능 구조 제거. Brenk는 승인약을 떨어뜨려 쓰지 않음"),
    ("활성 예측 상위", "counts_stage2.csv", "2단계 상위 선택",
     "LightGBM 활성 예측 점수 상위"),
    ("골격 다양화", "counts_stage3.csv", "골격 다양화 통과",
     "점수 순으로 내려가며 같은 Bemis-Murcko 골격당 최대 3개까지만 담았다"),
    ("그래프 신경망 재순위 상위", "counts_stage4.csv", "4단계 상위 선택",
     "Chemprop D-MPNN으로 다시 매긴 순위의 상위"),
    ("용해도 기준 통과", "counts_stage5.csv", "용해도 통과",
     "CA2 억제제 승인약의 예측 logS 최솟값에서 모델 시험 MAE를 뺀 하한"),
    ("ADMET 통과", "counts_stage5.csv", "ADMET 통과",
     "승인약으로 보정한 백분위 기준"),
    # 도킹은 여기에 넣지 않는다. 재도킹 검증에 실패해 후보를 거르는 데 쓰지
    # 않았기 때문이다. 깔때기에 넣으면 거르는 단계처럼 보여 오해를 준다.
    # 이 단계가 거르는 것은 '학습·평가에 쓴 활성 자료에 있는 분자'다. ChEMBL에
    # 활성 기록이 있어도 pChEMBL 값이 비었거나 Kd로만 측정된 분자는 그 자료에
    # 들어가지 않았으므로 여기서 걸리지 않는다. 이름을 뭉뚱그리면 최종 후보에
    # 활성 기록이 있는 분자가 남은 것이 모순처럼 보인다.
    ("학습 자료의 활성 분자 제외", "counts_final.csv", "이미 알려진 활성 분자 제외",
     "학습·평가에 쓴 활성 자료(pChEMBL이 있는 Ki·IC50 기록)에 들어간 분자를 뺐다"),
    ("골격당 하나만 남김", "counts_final.csv", "골격당 하나만 남김",
     "같은 계열이 몰리지 않게 했다"),
    ("최종 후보", "counts_final.csv", "최종 후보",
     "합의 순위 상위. 수는 계산 비용이 아니라 보고 가능한 규모로 정했다"),
]


def load(fname):
    path = os.path.join(EXP, fname)
    if not os.path.exists(path):
        return None
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {r["stage"]: r for r in csv.DictReader(f)}


def main():
    cache, out, prev = {}, [], None
    for label, fname, key, why in FUNNEL:
        if fname not in cache:
            cache[fname] = load(fname)
        table = cache[fname]
        n, note = "", ""
        if table is None:
            note = f"아직 실행하지 않음 ({fname} 없음)"
        elif key not in table:
            note = f"{fname}에 '{key}' 행이 없음"
        else:
            n = int(table[key]["n"])
            note = table[key].get("note", "") or ""
        row = {"단계": label, "남은 수": n, "무엇을 걸렀는지": why,
               "출처": f"experiment/{fname}", "비고": note}
        if n != "" and prev is not None and n > prev:
            row["비고"] = (note + " · ").lstrip(" ·") + "!! 앞 단계보다 늘었다"
        if n != "":
            prev = n
        out.append(row)

    path = os.path.join(EXP, "counts_funnel.csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["단계", "남은 수", "무엇을 걸렀는지",
                                          "출처", "비고"])
        w.writeheader()
        w.writerows(out)

    print("=== 단계별 남은 후보 수 ===")
    for r in out:
        n = f"{r['남은 수']:,}" if r["남은 수"] != "" else "(아직)"
        flag = "  ← " + r["비고"] if "!!" in r["비고"] or "아직" in r["비고"] else ""
        print(f"  {r['단계']:<22} {n:>12}{flag}")
    print(f"\n저장: experiment/counts_funnel.csv")


if __name__ == "__main__":
    main()
