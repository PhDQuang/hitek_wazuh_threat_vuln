from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd


Task = Literal["binary", "multiclass"]


SURICATA_COMPATIBLE_FEATURES = [
    "Destination Port",
    "Flow Duration",
    "Total Fwd Packets",
    "Total Backward Packets",
    "Total Length of Fwd Packets",
    "Total Length of Bwd Packets",
    "Flow Bytes/s",
    "Flow Packets/s",
    "Down/Up Ratio",
    "Average Packet Size",
    "Avg Fwd Segment Size",
    "Avg Bwd Segment Size",
]


def find_csv_files(data_dir: Path) -> list[Path]:
    return sorted({*data_dir.rglob("*.csv"), *data_dir.rglob("*.csv.gz")})


@dataclass(frozen=True, slots=True)
class DatasetBundle:
    features: pd.DataFrame
    target: pd.Series
    sources: pd.Series
    original_labels: pd.Series


def clean_label(value: object) -> str:
    label = str(value).strip().replace("�", "-")
    return " ".join(label.split())


def grouped_label(label: str) -> str:
    lower = label.lower()
    if lower == "benign":
        return "benign"
    if "ddos" in lower or lower.startswith("dos ") or "heartbleed" in lower:
        return "dos"
    if "portscan" in lower:
        return "reconnaissance"
    if "patator" in lower or "brute force" in lower:
        return "brute_force"
    if "web attack" in lower or "xss" in lower or "sql injection" in lower:
        return "web_attack"
    if "bot" in lower:
        return "bot"
    if "infiltration" in lower:
        return "infiltration"
    return "other_attack"


def target_label(label: str, task: Task) -> str:
    if task == "binary":
        return "benign" if label.lower() == "benign" else "attack"
    return grouped_label(label)


def _sample_chunk(
    chunk: pd.DataFrame,
    task: Task,
    per_chunk_cap: int,
    random_state: int,
) -> pd.DataFrame:
    chunk.columns = chunk.columns.str.strip()
    if "Label" not in chunk.columns:
        raise ValueError("CICIDS CSV does not contain a Label column")
    chunk["_original_label"] = chunk["Label"].map(clean_label)
    chunk["_target"] = chunk["_original_label"].map(lambda value: target_label(value, task))
    parts: list[pd.DataFrame] = []
    for _, group in chunk.groupby("_target", sort=False):
        take = min(len(group), per_chunk_cap)
        parts.append(group.sample(n=take, random_state=random_state))
    return pd.concat(parts, ignore_index=True)


def load_sampled_dataset(
    data_dir: Path,
    task: Task = "binary",
    max_rows_per_class: int = 100_000,
    chunksize: int = 100_000,
    random_state: int = 42,
    feature_profile: Literal["full", "suricata"] = "full",
) -> DatasetBundle:
    """Load a bounded, class-aware CICIDS sample without holding all 2.8M rows."""

    files = find_csv_files(data_dir)
    if not files:
        raise FileNotFoundError(f"No CSV files found below {data_dir.resolve()}")

    sampled_chunks: list[pd.DataFrame] = []
    per_chunk_cap = max(2_000, max_rows_per_class // 8)
    selected_columns = set(SURICATA_COMPATIBLE_FEATURES) | {"Label"}
    usecols = (
        (lambda column: column.strip() in selected_columns)
        if feature_profile == "suricata"
        else None
    )
    for file_index, csv_file in enumerate(files):
        for chunk_index, chunk in enumerate(
            pd.read_csv(
                csv_file,
                chunksize=chunksize,
                encoding_errors="replace",
                low_memory=False,
                usecols=usecols,
            )
        ):
            sampled = _sample_chunk(
                chunk,
                task=task,
                per_chunk_cap=per_chunk_cap,
                random_state=random_state + file_index * 1000 + chunk_index,
            )
            sampled["_source"] = csv_file.name
            sampled_chunks.append(sampled)

    combined = pd.concat(sampled_chunks, ignore_index=True)
    balanced_parts: list[pd.DataFrame] = []
    for class_index, (_, group) in enumerate(combined.groupby("_target", sort=True)):
        take = min(len(group), max_rows_per_class)
        balanced_parts.append(
            group.sample(n=take, random_state=random_state + class_index)
        )
    sampled = pd.concat(balanced_parts, ignore_index=True).sample(
        frac=1.0, random_state=random_state
    )

    target = sampled.pop("_target").astype(str)
    sources = sampled.pop("_source").astype(str)
    original_labels = sampled.pop("_original_label").astype(str)
    sampled = sampled.drop(columns=["Label"], errors="ignore")

    # Column names in CICIDS contain leading spaces and one duplicate header.
    sampled.columns = sampled.columns.str.strip()
    sampled = sampled.loc[:, ~sampled.columns.duplicated()].copy()
    features = sampled.apply(pd.to_numeric, errors="coerce")
    features = features.replace([np.inf, -np.inf], np.nan)
    all_missing = features.columns[features.isna().all()]
    if len(all_missing):
        features = features.drop(columns=list(all_missing))
    if feature_profile == "suricata":
        missing_features = [name for name in SURICATA_COMPATIBLE_FEATURES if name not in features]
        if missing_features:
            raise ValueError(f"Dataset is missing Suricata profile features: {missing_features}")
        features = features[SURICATA_COMPATIBLE_FEATURES].copy()

    return DatasetBundle(
        features=features,
        target=target.reset_index(drop=True),
        sources=sources.reset_index(drop=True),
        original_labels=original_labels.reset_index(drop=True),
    )
