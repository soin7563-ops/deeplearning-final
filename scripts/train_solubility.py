"""용해도(logS) 예측 모델 두 종을 같은 분할에서 비교한다.

수업 실습의 predict.py는 ESOL 자료로 은닉층 32·16 MLP를 학습한다. 그 구성을 그대로
재현해 기준선으로 두고, 같은 입력·같은 분할에서 LightGBM을 함께 학습해 비교한다.
더 나은 쪽을 후보 판정에 쓰고, 비교 결과는 모델 선정 근거로 남긴다.

평가는 Murcko 골격 단위로 나눈다. 같은 골격이 학습과 평가에 동시에 들어가면
성능이 실제보다 좋아 보이기 때문이다.

출력(experiment/)
  model_solubility_metrics.csv    두 모델의 분할별 성능
  model_solubility_test_pred.csv  평가셋 실제값·예측값
  (models/) solubility_mlp.pkl, solubility_lgbm.txt
"""
import json, os, pickle
import numpy as np
import pandas as pd
import lightgbm as lgb
from rdkit import Chem, RDLogger
from rdkit.Chem import Descriptors as D, Crippen, Lipinski as L
from rdkit.Chem.Scaffolds import MurckoScaffold as M
from sklearn.model_selection import GroupShuffleSplit
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

RDLogger.DisableLog("rdApp.*")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA, EXP = os.path.join(HERE, "data"), os.path.join(HERE, "experiment")
MODELS = os.path.join(HERE, "models")
os.makedirs(MODELS, exist_ok=True)
SEED = 13
ESOL = os.path.join(DATA, "delaney-processed.csv")
TARGET_COL = "measured log solubility in mols per litre"

# 수업 실습 predict.py와 같은 6개 기술자를 쓴다(비교 가능성 유지)
FEATS = [("MW", D.MolWt), ("cLogP", Crippen.MolLogP), ("HBD", L.NumHDonors),
         ("HBA", L.NumHAcceptors), ("TPSA", D.TPSA), ("RotB", L.NumRotatableBonds)]


def feat(m):
    return [fn(m) for _, fn in FEATS]


d = pd.read_csv(ESOL)
mols = [Chem.MolFromSmiles(s) for s in d.smiles]
keep = [i for i, m in enumerate(mols) if m is not None]
d, mols = d.iloc[keep].reset_index(drop=True), [mols[i] for i in keep]
X = np.array([feat(m) for m in mols], dtype=np.float64)
y = d[TARGET_COL].to_numpy(dtype=np.float64)
groups = [M.MurckoScaffoldSmiles(mol=m) or "(acyclic)" for m in mols]
print(f"ESOL {len(d):,}개 · 골격 {len(set(groups)):,}종")

tr, te = next(GroupShuffleSplit(n_splits=1, test_size=.2, random_state=SEED)
              .split(X, y, groups))
print(f"학습 {len(tr):,} · 평가 {len(te):,} (골격 단위 분리)")

mlp = make_pipeline(StandardScaler(),
                    MLPRegressor(hidden_layer_sizes=(32, 16), early_stopping=True,
                                 max_iter=1000, random_state=SEED))
mlp.fit(X[tr], y[tr])

gbm = lgb.LGBMRegressor(n_estimators=600, learning_rate=0.05, num_leaves=31,
                        min_child_samples=10, subsample=0.8, subsample_freq=1,
                        colsample_bytree=0.9, random_state=SEED, n_jobs=8, verbose=-1)
gbm.fit(X[tr], y[tr])


def metrics(name, model):
    rows = []
    for split, idx in [("train", tr), ("test", te)]:
        p = model.predict(X[idx])
        rows.append({"model": name, "split": split, "n": len(idx),
                     "MAE": round(float(mean_absolute_error(y[idx], p)), 3),
                     "RMSE": round(float(np.sqrt(mean_squared_error(y[idx], p))), 3),
                     "R2": round(float(r2_score(y[idx], p)), 3)})
    return rows


rows = metrics("MLP(32,16) 수업 재현", mlp) + metrics("LightGBM", gbm)
base = float(y[tr].mean())
rows.append({"model": "평균 예측 기준선", "split": "test", "n": len(te),
             "MAE": round(float(np.abs(y[te] - base).mean()), 3),
             "RMSE": round(float(np.sqrt(((y[te] - base) ** 2).mean())), 3), "R2": 0.0})
met = pd.DataFrame(rows)
met.to_csv(os.path.join(EXP, "model_solubility_metrics.csv"), index=False,
           encoding="utf-8-sig")
print("\n=== 용해도 모델 비교 (골격 분할) ===")
print(met.to_string(index=False))

mlp_mae = met[(met.model.str.startswith("MLP")) & (met.split == "test")].MAE.iloc[0]
gbm_mae = met[(met.model == "LightGBM") & (met.split == "test")].MAE.iloc[0]
chosen = "LightGBM" if gbm_mae < mlp_mae else "MLP"
print(f"\n채택: {chosen} (평가 MAE {min(mlp_mae, gbm_mae):.3f} vs "
      f"{max(mlp_mae, gbm_mae):.3f})")

out = pd.DataFrame({
    "smiles": d.smiles.iloc[te].values,
    "measured_logS": y[te],
    "pred_mlp": np.round(mlp.predict(X[te]), 3),
    "pred_lgbm": np.round(gbm.predict(X[te]), 3),
    "scaffold": [groups[i] for i in te],
})
out.to_csv(os.path.join(EXP, "model_solubility_test_pred.csv"), index=False,
           encoding="utf-8-sig")

with open(os.path.join(MODELS, "solubility_mlp.pkl"), "wb") as f:
    pickle.dump(mlp, f)
gbm.booster_.save_model(os.path.join(MODELS, "solubility_lgbm.txt"))
with open(os.path.join(MODELS, "solubility_spec.json"), "w", encoding="utf-8") as f:
    json.dump({"features": [n for n, _ in FEATS], "seed": SEED, "chosen": chosen,
               "train_n": int(len(tr)), "test_n": int(len(te)),
               "test_mae_mlp": float(mlp_mae), "test_mae_lgbm": float(gbm_mae)},
              f, ensure_ascii=False, indent=2)
print("모델 저장 완료")
