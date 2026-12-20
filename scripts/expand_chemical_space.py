"""ChEMBL 바깥으로 화학 공간을 넓힌다.

왜 넓히는가
  ChEMBL에 있는 분자만 보면 이미 누군가 만들어 본 것 중에서만 고르게 된다.
  표적에 맞는 새 구조를 찾으려면 목록에 없는 분자도 만들어 봐야 한다.

어떻게 넓히는가
  1. 조각 내기(BRICS). 활성이 강한 분자와 승인된 약을 결합 가능한 조각으로
     쪼갠다. BRICS는 실제 합성에서 흔히 쓰이는 결합만 끊으므로, 나온 조각을
     다시 이으면 만들 수 있을 법한 분자가 된다.
  2. 다시 잇기. 조각을 무작위로 이어 붙여 새 분자를 만든다. 씨앗을 고정해
     같은 결과가 다시 나오게 한다.
  3. 아연 결합기 요구. CA2는 아연 금속효소라 억제제가 아연에 직접 붙는
     작용기를 가져야 한다. 이건 주장이 아니라 이 연구의 자료에서 잰 사실이다.
     활성이 강한 분자(pChEMBL>=8)의 95.3%가 1차 설폰아미드를 가진 반면
     약한 분자(<6)는 45.8%였다. 그래서 1차 설폰아미드가 없는 분자는 버린다.
  4. 같은 잣대로 거르기. 새로 만든 분자도 ChEMBL 후보와 똑같은 1단계 규칙과
     활성 예측 모델을 거친다. 그래야 둘을 나란히 비교할 수 있다.
  5. 새것인지 확인. 1단계를 통과한 ChEMBL 분자 목록에 이미 있으면 새것이
     아니므로 표시한다.

REINVENT를 쓰지 않은 이유는 experiment/models_not_used.csv에 적었다.

출력(experiment/)
  generated_molecules.csv        만든 분자와 판정·점수
  counts_generated.csv           단계별 개수
  chemical_space_comparison.csv  ChEMBL 후보와의 비교
"""
import argparse, csv, json, os, random, sys

import numpy as np
import pandas as pd
from rdkit import Chem, RDLogger
from rdkit.Chem import AllChem, BRICS, Crippen, Descriptors, Lipinski
from rdkit.Chem.Scaffolds import MurckoScaffold

RDLogger.DisableLog("rdApp.*")

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP, DATA, MODELS = (os.path.join(HERE, "experiment"), os.path.join(HERE, "data"),
                     os.path.join(HERE, "models"))
SEED = 13
ZN_BINDER = Chem.MolFromSmarts("[SX4](=O)(=O)[NX3;H2,H1]")
ALLOWED = {"H", "B", "C", "N", "O", "F", "Si", "P", "S", "Se", "Cl", "Br", "I"}


def passes_stage1_rules(mol):
    """1단계와 똑같은 규칙을 적용한다. 기준이 다르면 비교할 수 없다."""
    if "." in Chem.MolToSmiles(mol):
        return False, "mixture"
    for at in mol.GetAtoms():
        if at.GetSymbol() not in ALLOWED:
            return False, "bad_element"
    mw = Descriptors.MolWt(mol)
    logp = Crippen.MolLogP(mol)
    hbd = Lipinski.NumHDonors(mol)
    hba = Lipinski.NumHAcceptors(mol)
    v = sum([mw > 500, logp > 5, hbd > 5, hba > 10])
    if v >= 2:
        return False, "ro5_fail"
    return True, "pass"


def pains_catalog():
    from rdkit.Chem import FilterCatalog
    p = FilterCatalog.FilterCatalogParams()
    for name in ("PAINS_A", "PAINS_B", "PAINS_C"):
        p.AddCatalog(getattr(FilterCatalog.FilterCatalogParams.FilterCatalogs, name))
    return FilterCatalog.FilterCatalog(p)


def featurise(smiles):
    """2단계가 쓴 것과 '똑같은' 특징을 만든다.

    여기서 특징 계산을 다시 짜면 학습 때와 조금이라도 달라질 수 있고, 그러면
    점수를 나란히 비교할 수 없다. 그래서 2단계 스크립트의 함수를 그대로 불러
    쓴다. 기술자 목록이 학습 때와 같은지는 그 쪽에서 확인한다.
    """
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import stage2_lgbm_score as s2
    s2._init()
    rows, X = s2.featurise([{"smiles": s} for s in smiles])
    if len(rows) != len(smiles):
        raise SystemExit("특징을 만들지 못한 분자가 있다")
    return X


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--attempts", type=int, default=120_000,
                    help="조각을 이어 붙여 볼 횟수")
    ap.add_argument("--keep", type=int, default=3000, help="최종으로 남길 수")
    a = ap.parse_args()
    random.seed(SEED)

    # --- 1. 조각을 낼 분자 모으기 ------------------------------------------
    act = pd.read_csv(os.path.join(EXP, "activity_dataset.csv"))
    strong = act[act.pchembl >= 8].smiles.tolist()
    cal = pd.read_csv(os.path.join(EXP, "admet_threshold_calibration.csv"))
    drugs = cal.drop_duplicates("drug")[["drug", "smiles"]] \
        if "smiles" in cal.columns else pd.DataFrame()
    donors = list(dict.fromkeys(strong))
    print(f"조각을 낼 분자 {len(donors):,}개 (pChEMBL>=8인 알려진 활성 분자)")

    # --- 2. BRICS로 조각 내기 ----------------------------------------------
    frags = set()
    for s in donors:
        m = Chem.MolFromSmiles(s)
        if m is None:
            continue
        frags |= BRICS.BRICSDecompose(m, returnMols=False)
    print(f"나온 조각 {len(frags):,}종")

    # --- 3. 다시 이어 붙이기 ------------------------------------------------
    # 조각을 집합 그대로 순회하면 실행할 때마다 순서가 달라진다(파이썬이 문자열
    # 해시를 실행마다 바꾸기 때문이다). 순서가 달라지면 만들어지는 분자도 달라져
    # 재현이 안 된다. 그래서 정렬해 순서를 고정한다.
    fmols = [Chem.MolFromSmiles(f) for f in sorted(frags)]
    fmols = [m for m in fmols if m is not None]
    built, seen = [], set()
    gen = BRICS.BRICSBuild(fmols, scrambleReagents=True, maxDepth=3)
    for i, m in enumerate(gen):
        if i >= a.attempts or len(built) >= a.keep * 6:
            break
        try:
            Chem.SanitizeMol(m)
            s = Chem.MolToSmiles(m)
        except Exception:
            continue
        if s in seen:
            continue
        seen.add(s)
        built.append(s)
    print(f"이어 붙여 만든 서로 다른 분자 {len(built):,}개 "
          f"(시도 {min(a.attempts, i + 1):,}회)")

    # --- 4. 거르기 -----------------------------------------------------------
    cat = pains_catalog()
    rows, n_no_zn, n_rule, n_pains = [], 0, 0, 0
    for s in built:
        m = Chem.MolFromSmiles(s)
        if m is None:
            continue
        if not m.HasSubstructMatch(ZN_BINDER):
            n_no_zn += 1
            continue
        ok, why = passes_stage1_rules(m)
        if not ok:
            n_rule += 1
            continue
        if cat.HasMatch(m):
            n_pains += 1
            continue
        rows.append({
            "smiles": s,
            "MW": round(Descriptors.MolWt(m), 2),
            "cLogP": round(Crippen.MolLogP(m), 2),
            "TPSA": round(Descriptors.TPSA(m), 2),
            # 고리가 없는 분자는 골격이 빈 문자열로 나온다. 그대로 두면
            # CSV에 썼다가 다시 읽을 때 결측이 되어 골격 수가 하나 줄고,
            # 표와 그림의 숫자가 어긋난다. 이름을 붙여 둔다.
            "scaffold": (MurckoScaffold.MurckoScaffoldSmiles(mol=m)
                         or "(비고리)"),
        })
    print(f"아연 결합기 없음 {n_no_zn:,} · 1단계 규칙 탈락 {n_rule:,} · "
          f"PAINS {n_pains:,} → 남은 분자 {len(rows):,}개")
    if n_no_zn == 0:
        print("  주의: 아연 결합기 조건으로 걸러진 분자가 없다. 조각을 낸 분자가"
              " 대부분 설폰아미드를 품고 있어 조각에도 그대로 남았기 때문이다."
              " 이 조건은 결과를 바꾸지 않았다.")
    if not rows:
        sys.exit("남은 분자가 없다")

    d = pd.DataFrame(rows).head(a.keep).reset_index(drop=True)
    d.insert(0, "id", [f"GEN{i:05d}" for i in range(len(d))])

    # --- 5. ChEMBL에 이미 있는지 확인 ---------------------------------------
    known = set()
    src = os.path.join(EXP, "stage1_pass.csv")
    if os.path.exists(src):
        for chunk in pd.read_csv(src, usecols=["smiles"], chunksize=500_000):
            known |= set(chunk.smiles)
    d["chembl에 이미 있음"] = [int(s in known) for s in d.smiles]
    n_new = int((d["chembl에 이미 있음"] == 0).sum())
    print(f"ChEMBL 1단계 통과 목록과 대조: 새 구조 {n_new:,} / "
          f"이미 있음 {len(d) - n_new:,}")

    # --- 6. 같은 모델로 점수 매기기 -----------------------------------------
    import lightgbm as lgb
    booster = lgb.Booster(model_file=os.path.join(MODELS, "lgbm_activity.txt"))
    X = featurise(d.smiles.tolist())
    d["pred_pchembl"] = np.round(booster.predict(X), 4)
    d = d.sort_values("pred_pchembl", ascending=False).reset_index(drop=True)
    d.to_csv(os.path.join(EXP, "generated_molecules.csv"), index=False,
             encoding="utf-8-sig")

    # --- 7. ChEMBL 후보와 나란히 비교 ---------------------------------------
    s4 = pd.read_csv(os.path.join(EXP, "stage4_rescored.csv"))
    cut = 7.276  # 2단계에서 상위 50,000개를 고른 기준
    cmp_rows = [
        {"집합": "ChEMBL 상위 후보 (4단계)", "분자 수": len(s4),
         "서로 다른 골격 수": s4.scaffold.nunique(),
         "예측 pChEMBL 중앙값": round(float(s4.pred_pchembl.median()), 3),
         "2단계 기준(7.276) 이상 비율(%)":
             round(float((s4.pred_pchembl >= cut).mean() * 100), 1)},
        {"집합": "새로 만든 분자", "분자 수": len(d),
         "서로 다른 골격 수": d.scaffold.nunique(),
         "예측 pChEMBL 중앙값": round(float(d.pred_pchembl.median()), 3),
         "2단계 기준(7.276) 이상 비율(%)":
             round(float((d.pred_pchembl >= cut).mean() * 100), 1)},
    ]
    new_scaf = set(d.scaffold) - set(s4.scaffold)
    pd.DataFrame(cmp_rows).to_csv(
        os.path.join(EXP, "chemical_space_comparison.csv"), index=False,
        encoding="utf-8-sig")

    with open(os.path.join(EXP, "counts_generated.csv"), "w", newline="",
              encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["stage", "n", "note"])
        w.writerow(["조각을 낸 분자", len(donors), "pChEMBL>=8 알려진 활성"])
        w.writerow(["나온 조각", len(frags), "BRICS 분해"])
        w.writerow(["이어 붙여 만든 분자", len(built), f"씨앗 {SEED}"])
        w.writerow(["아연 결합기 없어 탈락", n_no_zn,
                    "1차 설폰아미드 없음. 강한 활성의 95.3%가 보유"])
        w.writerow(["1단계 규칙 탈락", n_rule, "Ro5·원소·혼합물"])
        w.writerow(["PAINS 탈락", n_pains, ""])
        w.writerow(["최종 생성 분자", len(d), ""])
        w.writerow(["  그중 ChEMBL에 없는 새 구조", n_new, ""])
        w.writerow(["  ChEMBL 후보에 없던 새 골격", len(new_scaf), ""])

    print("\n=== ChEMBL 후보와 비교 ===")
    print(pd.DataFrame(cmp_rows).to_string(index=False))
    print(f"\nChEMBL 후보에 없던 새 골격 {len(new_scaf):,}종")
    print("저장: experiment/generated_molecules.csv, counts_generated.csv, "
          "chemical_space_comparison.csv")


if __name__ == "__main__":
    main()
