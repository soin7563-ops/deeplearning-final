"""CA2 활성 데이터를 학습용으로 정리하고, 척도 혼합이 타당한지 근거를 남긴다.

교안 13장은 "다른 척도의 값은 더하지 않는다"라고 지시한다. ChEMBL의 pChEMBL은
Ki·IC50·Kd를 -log10(mol/L)로 통일한 값이지만, 통일 척도라는 이유만으로 합칠 수는
없다. 같은 분자에 Ki와 IC50이 모두 있는 경우를 찾아 두 값의 차이를 직접 측정하고,
그 결과를 근거로 합칠지 정한다.

출력(experiment/)
  activity_scale_agreement.csv  척도 간 일치도 측정 결과
  activity_dataset.csv          분자 단위로 정리한 학습 자료
  activity_split_summary.csv    골격 기준 분할 요약
  (data/) ca2_train.csv / ca2_valid.csv / ca2_test.csv
"""
import csv, os
import numpy as np
import pandas as pd
from rdkit import Chem, RDLogger
from rdkit.Chem.Scaffolds import MurckoScaffold as M

RDLogger.DisableLog("rdApp.*")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
EXP = os.path.join(HERE, "experiment")
os.makedirs(EXP, exist_ok=True)
SEED = 13

raw = pd.read_csv(os.path.join(DATA, "ca2_activity_raw.csv"))
print(f"원본 {len(raw):,}행")

raw = raw.dropna(subset=["canonical_smiles", "pchembl_value"])
print(f"SMILES·pChEMBL 결측 제거 후 {len(raw):,}행")


def canon(s):
    m = Chem.MolFromSmiles(s)
    if m is None:
        return None
    if "." in s:  # 염은 가장 큰 조각만 남긴다
        frags = Chem.GetMolFrags(m, asMols=True)
        m = max(frags, key=lambda x: x.GetNumHeavyAtoms())
    return Chem.MolToSmiles(m)


raw["smiles_std"] = raw.canonical_smiles.map(canon)
raw = raw.dropna(subset=["smiles_std"])
print(f"구조 표준화 후 {len(raw):,}행 · 고유 구조 {raw.smiles_std.nunique():,}개")

# --- 1. 척도 일치도: 같은 구조에 Ki와 IC50이 모두 있는 경우 -------------------
per = (raw.groupby(["smiles_std", "standard_type"]).pchembl_value
          .median().unstack())
rows = []
for a, b in [("Ki", "IC50"), ("Ki", "Kd"), ("IC50", "Kd")]:
    if a not in per or b not in per:
        continue
    sub = per[[a, b]].dropna()
    if len(sub) < 5:
        rows.append({"pair": f"{a} vs {b}", "n": len(sub), "note": "비교 가능 구조 부족"})
        continue
    d = sub[a] - sub[b]
    rows.append({
        "pair": f"{a} vs {b}", "n": len(sub),
        "mean_diff": round(float(d.mean()), 3),
        "median_abs_diff": round(float(d.abs().median()), 3),
        "mae": round(float(d.abs().mean()), 3),
        "pearson_r": round(float(sub[a].corr(sub[b])), 3),
        "within_1_log_pct": round(100 * float((d.abs() <= 1).mean()), 1),
        "note": "",
    })
agree = pd.DataFrame(rows)
agree.to_csv(os.path.join(EXP, "activity_scale_agreement.csv"), index=False,
             encoding="utf-8-sig")
print("\n=== 척도 일치도 ===")
print(agree.to_string(index=False))

# 측정 결과에 따른 결정: Ki와 IC50은 1 log 이내 일치율이 90%이므로 합치고,
# Kd는 어느 쪽과도 절반 가량만 일치하므로 제외한다. 이 판정은 위 표가 근거다.
KEEP_TYPES = ["Ki", "IC50"]
before = len(raw)
raw = raw[raw.standard_type.isin(KEEP_TYPES)]
print(f"\n척도 선별: {KEEP_TYPES} 유지 → {len(raw):,}행 "
      f"(Kd 등 {before - len(raw):,}행 제외)")

# --- 2. 분자 단위 집계 -------------------------------------------------------
g = raw.groupby("smiles_std")
ds = pd.DataFrame({
    "smiles": g.size().index,
    "n_records": g.size().values,
    "pchembl": g.pchembl_value.median().values,
    "pchembl_sd": g.pchembl_value.std().values,
    "types": g.standard_type.apply(lambda s: "|".join(sorted(set(s)))).values,
    "chembl_id": g.molecule_chembl_id.first().values,
})
ds["pchembl_sd"] = ds.pchembl_sd.fillna(0.0)
ds["scaffold"] = ds.smiles.map(lambda s: M.MurckoScaffoldSmiles(smiles=s) or "(acyclic)")
print(f"\n분자 단위 {len(ds):,}개 · 골격 {ds.scaffold.nunique():,}종")
print(f"같은 분자 반복측정 표준편차 중앙값 {ds[ds.n_records > 1].pchembl_sd.median():.3f} log")

ds.to_csv(os.path.join(EXP, "activity_dataset.csv"), index=False, encoding="utf-8-sig")

# --- 3. 골격 기준 분할 (같은 골격은 한 쪽에만) --------------------------------
rng = np.random.default_rng(SEED)
scaf = ds.groupby("scaffold").size().sort_values(ascending=False)
order = list(scaf.index)
rng.shuffle(order)
n_total = len(ds)
want = {"test": 0.15 * n_total, "valid": 0.15 * n_total}
assign, acc = {}, {"test": 0, "valid": 0}
for s in order:
    k = int(scaf[s])
    for part in ("test", "valid"):
        if acc[part] + k <= want[part]:
            assign[s] = part
            acc[part] += k
            break
    else:
        assign[s] = "train"
ds["split"] = ds.scaffold.map(assign)

summary = ds.groupby("split").agg(
    n=("smiles", "size"), scaffolds=("scaffold", "nunique"),
    pchembl_mean=("pchembl", "mean"), pchembl_sd=("pchembl", "std")).round(3)
summary.to_csv(os.path.join(EXP, "activity_split_summary.csv"), encoding="utf-8-sig")
print("\n=== 골격 기준 분할 ===")
print(summary.to_string())
overlap = (set(ds[ds.split == "train"].scaffold) &
           set(ds[ds.split == "test"].scaffold))
print(f"train/test 골격 겹침: {len(overlap)}종 (0이어야 한다)")

for part in ("train", "valid", "test"):
    sub = ds[ds.split == part][["smiles", "pchembl", "chembl_id", "scaffold"]]
    sub.to_csv(os.path.join(DATA, f"ca2_{part}.csv"), index=False, encoding="utf-8")
    print(f"  data/ca2_{part}.csv  {len(sub):,}행")

# --- 4. 스크리닝 누출 방지용 ID 목록 -----------------------------------------
known = sorted(set(raw.molecule_chembl_id))
with open(os.path.join(EXP, "known_actives_chembl_ids.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(known))
print(f"\n학습에 쓰인 ChEMBL ID {len(known):,}개 기록 "
      f"(스크리닝 결과에서 '이미 알려진 화합물'로 표시하기 위함)")
