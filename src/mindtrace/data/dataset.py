"""Load and prepare the Kaggle 'Sentiment Analysis for Mental Health' dataset.

Download the CSV from Kaggle (dataset: suchintikasarkar/sentiment-analysis-for-mental-health)
into data/raw/Combined Data.csv. Columns: `statement`, `status`.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from ..config import load_config, resolve

RAW_CSV = resolve("data/raw/Combined Data.csv")


def load_raw(path: Path = RAW_CSV) -> pd.DataFrame:
    df = pd.read_csv(path)
    df = df.rename(columns={"statement": "text", "status": "label"})[["text", "label"]]
    return df.dropna().drop_duplicates(subset="text")


def merge_labels(df: pd.DataFrame) -> pd.DataFrame:
    """Map the original 7 classes to MindTrace's 5 (see configs/model.yaml: label_merge)."""
    mapping = load_config("model")["label_merge"]
    df = df.assign(label=df["label"].map(mapping))
    return df.dropna(subset=["label"])


def split(df: pd.DataFrame, seed: int = 42):
    """Stratified 80/10/10 train/val/test split."""
    train, rest = train_test_split(df, test_size=0.2, stratify=df["label"], random_state=seed)
    val, test = train_test_split(rest, test_size=0.5, stratify=rest["label"], random_state=seed)
    return train.reset_index(drop=True), val.reset_index(drop=True), test.reset_index(drop=True)


if __name__ == "__main__":
    d = merge_labels(load_raw())
    print(d["label"].value_counts())
    for name, part in zip(("train", "val", "test"), split(d)):
        out = resolve(f"data/processed/{name}.csv")
        out.parent.mkdir(parents=True, exist_ok=True)
        part.to_csv(out, index=False)
        print(f"{name}: {len(part)} rows -> {out}")
