"""양성 대조 점검: 승인된 CA2 억제제가 1단계 필터를 통과하는가.

필터가 실제 약을 떨어뜨리면 그 필터는 이 표적에 쓸 수 없다.
PAINS와 Brenk를 따로 평가해 어느 규칙이 문제인지도 가른다.
"""
import csv, os, sys
from rdkit import Chem, RDLogger
from rdkit.Chem import Descriptors as D, Crippen, Lipinski as L, FilterCatalog
from rdkit.Chem.Scaffolds import MurckoScaffold as M

RDLogger.DisableLog("rdApp.*")

DRUGS = [
    ("브린졸아미드", "CHEMBL220491", "CCN[C@H]1CN(CCCOC)S(=O)(=O)c2sc(S(N)(=O)=O)cc21"),
    ("도르졸아미드", "CHEMBL1201162", "CCN[C@H]1C[C@H](C)S(=O)(=O)c2sc(S(N)(=O)=O)cc21"),
    ("아세타졸아미드", "CHEMBL20", "CC(=O)Nc1nnc(S(N)(=O)=O)s1"),
    ("메타졸아미드", "CHEMBL19", "CC(=O)/N=c1/sc(S(N)(=O)=O)nn1C"),
    ("디클로르페나미드", "CHEMBL17", "NS(=O)(=O)c1cc(Cl)c(Cl)c(S(N)(=O)=O)c1"),
    ("토피라메이트", "CHEMBL220492",
     "CC1(C)O[C@@H]2[C@@H](CO[C@@]3(COS(N)(=O)=O)OC(C)(C)O[C@@H]23)O1"),
    ("에톡스졸아미드", "-", "CCOc1ccc2nc(S(N)(=O)=O)sc2c1"),
]

CATS = {}
for nm in ("PAINS_A", "PAINS_B", "PAINS_C", "BRENK"):
    p = FilterCatalog.FilterCatalogParams()
    p.AddCatalog(getattr(FilterCatalog.FilterCatalogParams.FilterCatalogs, nm))
    CATS[nm] = FilterCatalog.FilterCatalog(p)

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")
os.makedirs(EXP, exist_ok=True)
out_rows = []

print(f"{'약물':<14}{'MW':>8}{'cLogP':>8}{'HBD':>5}{'HBA':>5}{'위반':>5}  "
      f"{'PAINS':<8}{'Brenk':<32}판정")
print("-" * 104)
n_ro5, n_pains, n_brenk, n_all = 0, 0, 0, 0
for name, cid, smi in DRUGS:
    m = Chem.MolFromSmiles(smi)
    mw, lp = D.MolWt(m), Crippen.MolLogP(m)
    hbd, hba = L.NumHDonors(m), L.NumHAcceptors(m)
    v = int(mw > 500) + int(lp > 5) + int(hbd > 5) + int(hba > 10)
    pains = [c for k, c in CATS.items() if k.startswith("PAINS") and c.HasMatch(m)]
    ph = "통과" if not pains else "탈락"
    bh = CATS["BRENK"].GetFirstMatch(m)
    bs = "통과" if bh is None else bh.GetDescription()[:30]
    ok_ro5 = v <= 1
    ok = ok_ro5 and not pains and bh is None
    n_ro5 += ok_ro5
    n_pains += not pains
    n_brenk += bh is None
    n_all += ok
    print(f"{name:<14}{mw:>8.1f}{lp:>8.2f}{hbd:>5}{hba:>5}{v:>5}  {ph:<8}{bs:<32}"
          f"{'통과' if ok else '탈락'}")
    out_rows.append({
        "drug": name, "chembl_id": cid, "smiles": smi,
        "MW": round(mw, 2), "cLogP": round(lp, 2), "HBD": hbd, "HBA": hba,
        "ro5_violations": v, "ro5_pass": int(ok_ro5),
        "pains_pass": int(not pains),
        "brenk_pass": int(bh is None),
        "brenk_rule": "" if bh is None else bh.GetDescription(),
        "scaffold": M.MurckoScaffoldSmiles(mol=m) or "(acyclic)",
        "adopted_filter_pass": int(ok_ro5 and not pains),
    })

n = len(DRUGS)
print("-" * 104)
print(f"Ro5 위반<=1 통과: {n_ro5}/{n}   PAINS 통과: {n_pains}/{n}   "
      f"Brenk 통과: {n_brenk}/{n}   전체 통과: {n_all}/{n}")
print("\nMurcko 골격:")
for name, cid, smi in DRUGS:
    m = Chem.MolFromSmiles(smi)
    print(f"  {name:<14}{M.MurckoScaffoldSmiles(mol=m) or '(acyclic)'}")

path = os.path.join(EXP, "filter_selection_positive_controls.csv")
with open(path, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(out_rows[0]))
    w.writeheader()
    w.writerows(out_rows)
print(f"\n증거 저장: {path}")
print("채택 필터 = Ro5 위반<=1 + PAINS(A/B/C). Brenk는 채택하지 않는다"
      f" (승인약 {n - n_brenk}/{n} 탈락).")
