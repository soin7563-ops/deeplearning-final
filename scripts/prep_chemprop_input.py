"""Chemprop 2.x 입력 파일을 만든다.

chemprop 2.3은 분할을 별도 파일이 아니라 --splits-column 한 열로 받는다.
prep_activity_dataset.py가 만든 골격 기준 분할을 그대로 옮겨 적어,
LightGBM과 Chemprop이 완전히 같은 train/valid/test를 보게 한다.
"""
import os
import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")

parts = {"train": "train", "valid": "val", "test": "test"}
frames = []
for src, label in parts.items():
    d = pd.read_csv(os.path.join(DATA, f"ca2_{src}.csv"))
    d["split"] = label
    frames.append(d)

all_df = pd.concat(frames, ignore_index=True)[["smiles", "pchembl", "split",
                                               "chembl_id", "scaffold"]]
out = os.path.join(DATA, "ca2_chemprop.csv")
all_df.to_csv(out, index=False, encoding="utf-8")
print(all_df.split.value_counts().to_string())
print(f"저장: {out} ({len(all_df):,}행)")
