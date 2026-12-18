"""활성 예측 기준선: Morgan 지문 + RDKit 기술자 -> LightGBM 회귀.

이 모델의 역할은 두 가지다.
  1) 그래프 신경망(Chemprop)과 비교할 기준선. 신경망이 기준선을 못 이기면
     신경망을 쓸 이유가 없다.
  2) 2단계 통과 분자 수십만 개를 빠르게 점수 매기는 1차 선별기. 분자당 비용이
     신경망보다 훨씬 낮아 깔때기의 앞쪽에 둔다.

출력(experiment/)
  model_lgbm_metrics.csv     분할별 성능
  model_lgbm_test_pred.csv   시험셋 실제값과 예측값
  (models/) lgbm_activity.txt, lgbm_feature_spec.json
"""
import json, os, time
import numpy as np
import pandas as pd
import lightgbm as lgb
from rdkit import Chem, RDLogger, DataStructs
from rdkit.Chem import rdFingerprintGenerator, Descriptors as D, Crippen, Lipinski as L
from scipy.stats import spearmanr
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

RDLogger.DisableLog("rdApp.*")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA, EXP = os.path.join(HERE, "data"), os.path.join(HERE, "experiment")
MODELS = os.path.join(HERE, "models")
os.makedirs(MODELS, exist_ok=True)

FP_BITS, FP_RADIUS, SEED = 2048, 2, 13
GEN = rdFingerprintGenerator.GetMorganGenerator(radius=FP_RADIUS, fpSize=FP_BITS)
DESC = [("MW", D.MolWt), ("cLogP", Crippen.MolLogP), ("HBD", L.NumHDonors),
        ("HBA", L.NumHAcceptors), ("TPSA", D.TPSA), ("RotB", L.NumRotatableBonds),
        ("Rings", lambda m: m.GetRingInfo().NumRings()),
        ("ArRings", lambda m: sum(1 for r in m.GetRingInfo().AtomRings()
                                  if all(m.GetAtomWithIdx(i).GetIsAromatic() for i in r))),
        ("HeavyAtoms", lambda m: m.GetNumHeavyAtoms()),
        ("FracCSP3", D.FractionCSP3), ("MolMR", Crippen.MolMR),
        ("HeteroAtoms", lambda m: sum(1 for a in m.GetAtoms()
                                      if a.GetSymbol() not in ("C", "H")))]


def featurise(smiles):
    X = np.zeros((len(smiles), FP_BITS + len(DESC)), dtype=np.float32)
    ok = np.zeros(len(smiles), dtype=bool)
    for i, s in enumerate(smiles):
        m = Chem.MolFromSmiles(s)
        if m is None:
            continue
        arr = np.zeros((FP_BITS,), dtype=np.int8)
        DataStructs.ConvertToNumpyArray(GEN.GetFingerprint(m), arr)
        X[i, :FP_BITS] = arr
        X[i, FP_BITS:] = [fn(m) for _, fn in DESC]
        ok[i] = True
    return X, ok


def load(part):
    d = pd.read_csv(os.path.join(DATA, f"ca2_{part}.csv"))
    X, ok = featurise(d.smiles.tolist())
    return d[ok].reset_index(drop=True), X[ok]


t0 = time.time()
tr, Xtr = load("train")
va, Xva = load("valid")
te, Xte = load("test")
print(f"특징 생성 {time.time()-t0:.1f}s · 차원 {Xtr.shape[1]} "
      f"(지문 {FP_BITS} + 기술자 {len(DESC)})")
print(f"train {len(tr):,} · valid {len(va):,} · test {len(te):,}")

model = lgb.LGBMRegressor(
    n_estimators=3000, learning_rate=0.03, num_leaves=63, min_child_samples=15,
    subsample=0.8, subsample_freq=1, colsample_bytree=0.5,
    reg_lambda=1.0, random_state=SEED, n_jobs=14, verbose=-1)
model.fit(Xtr, tr.pchembl, eval_set=[(Xva, va.pchembl)], eval_metric="l1",
          callbacks=[lgb.early_stopping(100, verbose=False)])
print(f"최적 반복 {model.best_iteration_}회")


def evaluate(name, d, X):
    p = model.predict(X)
    return {
        "split": name, "n": len(d),
        "MAE": round(float(mean_absolute_error(d.pchembl, p)), 3),
        "RMSE": round(float(np.sqrt(mean_squared_error(d.pchembl, p))), 3),
        "R2": round(float(r2_score(d.pchembl, p)), 3),
        "Spearman": round(float(spearmanr(d.pchembl, p).statistic), 3),
    }, p


rows = []
for name, d, X in [("train", tr, Xtr), ("valid", va, Xva), ("test", te, Xte)]:
    r, p = evaluate(name, d, X)
    rows.append(r)
    if name == "test":
        out = d[["chembl_id", "smiles", "scaffold", "pchembl"]].copy()
        out["pred_pchembl"] = np.round(p, 3)
        out["abs_error"] = np.round(np.abs(p - d.pchembl), 3)
        out.to_csv(os.path.join(EXP, "model_lgbm_test_pred.csv"), index=False,
                   encoding="utf-8-sig")

# 기준 비교: 학습셋 평균으로만 예측했을 때
base = float(tr.pchembl.mean())
rows.append({"split": "test(평균예측 기준선)", "n": len(te),
             "MAE": round(float(np.abs(te.pchembl - base).mean()), 3),
             "RMSE": round(float(np.sqrt(((te.pchembl - base) ** 2).mean())), 3),
             "R2": 0.0, "Spearman": 0.0})

met = pd.DataFrame(rows)
met.to_csv(os.path.join(EXP, "model_lgbm_metrics.csv"), index=False, encoding="utf-8-sig")
print("\n=== LightGBM 성능 (골격 분할) ===")
print(met.to_string(index=False))

model.booster_.save_model(os.path.join(MODELS, "lgbm_activity.txt"))
with open(os.path.join(MODELS, "lgbm_feature_spec.json"), "w", encoding="utf-8") as f:
    json.dump({"fp_bits": FP_BITS, "fp_radius": FP_RADIUS,
               "descriptors": [n for n, _ in DESC], "seed": SEED,
               "best_iteration": int(model.best_iteration_)}, f,
              ensure_ascii=False, indent=2)
print(f"\n모델 저장: models/lgbm_activity.txt  (총 {time.time()-t0:.1f}s)")
