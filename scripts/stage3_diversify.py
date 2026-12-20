"""3단계: 2단계 상위 후보를 골격 단위로 다양화해 그래프 신경망 입력을 만든다.

2단계는 점수만 보고 상위를 뽑으므로, 잘 맞는 골격 하나에 후보가 몰릴 수 있다.
한 계열만 남으면 뒤 단계에서 아무리 걸러도 구조 다양성이 회복되지 않는다.
그래서 같은 Bemis-Murcko 골격에서 최대 N개까지만 남긴다.

학습에 쓰인 분자(known_active)는 여기서 제외하지 않는다. 뒤 단계까지 함께 끌고 가
깔때기가 실제로 활성 분자를 위로 올리는지 확인하는 데 쓴다(농축 검증).
최종 후보 목록에서만 '이미 알려진 화합물'로 따로 표시한다.

출력(experiment/)
  stage3_diverse.csv      골격 다양화를 거친 후보
  counts_stage3.csv       단계별 개수
  (data/) stage3_for_chemprop.csv   Chemprop 예측 입력
"""
import argparse, csv, os
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP, DATA = os.path.join(HERE, "experiment"), os.path.join(HERE, "data")
SRC = os.path.join(EXP, "stage2_scored_top.csv")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-scaffold", type=int, default=3,
                    help="같은 골격에서 남길 최대 개수")
    ap.add_argument("--keep", type=int, default=20000,
                    help="다양화 후 남길 전체 상한")
    a = ap.parse_args()

    with open(SRC, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    # 점수가 같을 때 ID로 순서를 정해야 다시 돌려도 같은 결과가 나온다.
    rows.sort(key=lambda r: (-float(r["pred_pchembl"]), r["id"]))
    print(f"2단계 상위 {len(rows):,}개 · 골격 "
          f"{len({r['scaffold'] for r in rows}):,}종")

    per = Counter()
    kept, dropped = [], 0
    for r in rows:
        sc = r["scaffold"]
        if per[sc] >= a.per_scaffold:
            dropped += 1
            continue
        per[sc] += 1
        kept.append(r)
        if len(kept) >= a.keep:
            break

    n_known = sum(int(r["known_active"]) for r in kept)
    print(f"골격당 최대 {a.per_scaffold}개 적용 → {len(kept):,}개 "
          f"(같은 골격 초과로 제외 {dropped:,}개)")
    print(f"골격 {len({r['scaffold'] for r in kept}):,}종 · "
          f"이미 알려진 활성 분자 {n_known:,}개 포함")

    head = list(kept[0].keys())
    with open(os.path.join(EXP, "stage3_diverse.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=head)
        w.writeheader()
        w.writerows(kept)

    with open(os.path.join(DATA, "stage3_for_chemprop.csv"), "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["smiles", "id"])
        for r in kept:
            w.writerow([r["smiles"], r["id"]])

    with open(os.path.join(EXP, "counts_stage3.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["stage", "n", "note"])
        w.writerow(["2단계 상위", len(rows), "stage2_scored_top.csv"])
        # 산수가 맞아야 한다. 50,000 - 6,431 != 20,000이라 '초과 제외'만 적으면
        # 나머지가 어디로 갔는지 설명되지 않는다. 실제 동작은 점수 순으로
        # 내려가며 담다가 목표 수를 채우면 멈추는 것이고, 그 아래는 보지 않았다.
        unseen = len(rows) - len(kept) - dropped
        w.writerow(["골격 다양화 통과", len(kept),
                    f"점수 순으로 내려가며 골격당 최대 {a.per_scaffold}개까지 담아 "
                    f"{len(kept):,}개를 채웠다. 담는 동안 골격 상한으로 "
                    f"{dropped:,}개를 건너뛰었고, 채운 시점 아래의 "
                    f"{unseen:,}개는 보지 않았다"])
        w.writerow(["남은 골격 수", len({r['scaffold'] for r in kept}), ""])
        w.writerow(["그중 기학습 활성 분자", n_known, "농축 검증용 표시"])
    print("저장: experiment/stage3_diverse.csv, data/stage3_for_chemprop.csv")


if __name__ == "__main__":
    main()
