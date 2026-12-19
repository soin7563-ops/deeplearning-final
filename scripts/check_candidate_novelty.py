"""최종 후보가 정말 '알려지지 않은' 분자인지 ChEMBL에 직접 물어본다.

왜 확인하는가
  학습 자료는 pChEMBL 값이 있는 기록만 모아 만들었다. 그런데 ChEMBL에는
  CA2에 대해 활성이 보고됐지만 pChEMBL 값이 없는 기록도 있다. 그런 분자는
  학습에 쓰이지 않았으므로 'known_active' 표시가 붙지 않고, 결과적으로
  최종 후보에 들어올 수 있다. 이미 알려진 분자를 새로 찾았다고 말하면 안 되므로
  후보마다 CA2 활성 기록이 있는지 다시 조회한다.

  이 조회는 두 가지로 쓰인다.
  - 활성 기록이 있다면: 깔때기가 실제 CA2 억제제를 골라냈다는 증거다.
    다만 '새로 찾은 분자'로 보고하면 안 된다.
  - 기록이 없다면: 모델이 내놓은 예측이고 아직 실험으로 확인된 바 없다.

출력: experiment/final_candidates_novelty.csv
"""
import csv, json, math, os, sys, time, urllib.parse, urllib.request

import pandas as pd
from rdkit import Chem
from rdkit.Chem.Scaffolds import MurckoScaffold as Murcko

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXP = os.path.join(HERE, "experiment")
BASE = "https://www.ebi.ac.uk/chembl/api/data"
CA2 = "CHEMBL205"


def get(path, params, tries=5):
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))
    return None


def main():
    src = os.path.join(EXP, "final_candidates.csv")
    if not os.path.exists(src):
        sys.exit("final_candidates.csv가 없다")
    d = pd.read_csv(src)
    print(f"후보 {len(d)}개에 대해 ChEMBL의 CA2 활성 기록을 조회한다")

    training = pd.read_csv(os.path.join(HERE, "data", "ca2_train.csv"))
    train_scaffolds = set()
    for smi in training["smiles"].dropna():
        mol = Chem.MolFromSmiles(smi)
        if mol:
            train_scaffolds.add(Murcko.MurckoScaffoldSmiles(mol=mol) or "(acyclic)")
    rows = []
    for i, (_, r) in enumerate(d.iterrows(), 1):
        res = get("activity", {
            "molecule_chembl_id": r["id"],
            "target_chembl_id": CA2,
            "limit": 100,
            "format": "json",
        })
        acts = res.get("activities", []) if res else []
        types = sorted({a.get("standard_type") for a in acts
                        if a.get("standard_type")})

        # pChEMBL 값이 비어 있어도 Ki/IC50 원값이 있으면 직접 환산한다.
        # 학습 자료는 pChEMBL이 있는 기록만 모았으므로, 이런 분자는 학습에
        # 쓰이지 않았다. 즉 모델이 처음 보는 분자에 대한 예측이다.
        best, best_src = "", ""
        for act in acts:
            if act.get("pchembl_value"):
                v, src = float(act["pchembl_value"]), "ChEMBL pChEMBL"
            elif (act.get("standard_value") and act.get("standard_units") == "nM"
                  and act.get("standard_type") in ("Ki", "IC50", "Kd")
                  and act.get("standard_relation") in ("=", None)):
                val = float(act["standard_value"])
                if val <= 0:
                    continue
                v = -math.log10(val * 1e-9)
                src = f"{act['standard_type']} {val} nM에서 환산"
            else:
                continue
            if best == "" or v > best:
                best, best_src = round(v, 2), src

        mol = Chem.MolFromSmiles(r["smiles"])
        scaffold = Murcko.MurckoScaffoldSmiles(mol=mol) or "(acyclic)"
        rows.append({
            "학습 골격 포함": int(scaffold in train_scaffolds),
            "순위": r["순위"],
            "chembl_id": r["id"],
            "예측 pChEMBL(LightGBM)": r["pred_pchembl"],
            "예측 pChEMBL(Chemprop)": round(float(r["pred_chemprop"]), 3),
            "CA2 활성 기록 수": len(acts),
            "기록된 측정 종류": ", ".join(types),
            "실측 pChEMBL": best,
            "실측값 출처": best_src,
            "예측 오차(log)": (round(abs(float(r["pred_pchembl"]) - best), 2)
                           if best != "" else ""),
            "판정": ("CA2 활성이 이미 보고된 분자" if acts
                   else "CA2 활성 기록 없음 (모델 예측만 있음)"),
        })
        if i % 10 == 0 or i == len(d):
            print(f"  {i}/{len(d)} 조회", flush=True)
        time.sleep(0.15)

    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(EXP, "final_candidates_novelty.csv"), index=False,
               encoding="utf-8-sig")

    n_known = int((out["CA2 활성 기록 수"] > 0).sum())
    n_new = len(out) - n_known
    print(f"\n=== 결과 ===")
    print(f"CA2 활성이 이미 보고된 분자  {n_known} / {len(out)}")
    print(f"활성 기록이 없는 분자        {n_new} / {len(out)}")
    if n_known:
        k = out[out["CA2 활성 기록 수"] > 0]
        print("\n=== 학습에 쓰이지 않은 분자에 대한 예측과 실측 비교 ===")
        print("이 분자들은 pChEMBL 값이 비어 있어 학습 자료에서 빠졌다. "
              "모델은 활성을 전혀 모르는 상태로 예측했다.")
        print(k[["순위", "chembl_id", "예측 pChEMBL(LightGBM)",
                 "예측 pChEMBL(Chemprop)", "실측 pChEMBL", "예측 오차(log)",
                 "실측값 출처"]].to_string(index=False))
        err = pd.to_numeric(k["예측 오차(log)"], errors="coerce").dropna()
        if len(err):
            print(f"\n이 분자들에 대한 평균 절대오차 {err.mean():.2f} log "
                  f"(표본 {len(err)}건; 시험 MAE와 직접 비교하지 않는다)")
    print("\n저장: experiment/final_candidates_novelty.csv")


if __name__ == "__main__":
    main()
