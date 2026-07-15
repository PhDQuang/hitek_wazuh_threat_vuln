from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

os.environ.setdefault("MPLCONFIGDIR", "/tmp/wazuh-ai-matplotlib")
import matplotlib.pyplot as plt

from training.dataset import SURICATA_COMPATIBLE_FEATURES, clean_label, find_csv_files


def build_eda(data_dir: Path, output_dir: Path, sample_rows: int, random_state: int) -> dict[str, Any]:
    files = find_csv_files(data_dir)
    if not files:
        raise FileNotFoundError(f"No clean CSV files found below {data_dir.resolve()}")
    output_dir.mkdir(parents=True, exist_ok=True)
    labels: Counter[str] = Counter()
    samples: list[pd.DataFrame] = []
    total_rows = 0
    per_chunk_sample = max(500, sample_rows // max(len(files) * 4, 1))

    for file_index, csv_file in enumerate(files):
        for chunk_index, chunk in enumerate(
            pd.read_csv(csv_file, chunksize=100_000, encoding_errors="replace", low_memory=False)
        ):
            chunk.columns = chunk.columns.str.strip()
            chunk["Label"] = chunk["Label"].map(clean_label)
            labels.update(chunk["Label"].value_counts().to_dict())
            total_rows += len(chunk)
            take = min(len(chunk), per_chunk_sample)
            samples.append(
                chunk.sample(n=take, random_state=random_state + file_index * 1000 + chunk_index)
            )

    sample = pd.concat(samples, ignore_index=True)
    if len(sample) > sample_rows:
        sample = sample.sample(n=sample_rows, random_state=random_state)
    target = sample.pop("Label")
    numeric = sample.apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    numeric = numeric.loc[:, ~numeric.columns.duplicated()]

    class_figure, class_axis = plt.subplots(figsize=(10, 6))
    class_counts = pd.Series(labels).sort_values(ascending=False)
    class_counts.plot(kind="bar", ax=class_axis, color="#2878B5")
    class_axis.set_yscale("log")
    class_axis.set_ylabel("Rows (log scale)")
    class_axis.set_title("CICIDS2017 clean class distribution")
    class_figure.tight_layout()
    class_figure.savefig(output_dir / "class_distribution.png", dpi=160)
    plt.close(class_figure)

    variances = numeric.var().sort_values(ascending=False)
    correlation_features = list(variances.head(20).index)
    correlation = numeric[correlation_features].corr()
    corr_figure, corr_axis = plt.subplots(figsize=(12, 10))
    image = corr_axis.imshow(correlation, cmap="coolwarm", vmin=-1, vmax=1)
    corr_axis.set_xticks(range(len(correlation_features)), correlation_features, rotation=90, fontsize=7)
    corr_axis.set_yticks(range(len(correlation_features)), correlation_features, fontsize=7)
    corr_axis.set_title("Correlation of 20 highest-variance sampled features")
    corr_figure.colorbar(image, ax=corr_axis, fraction=0.03)
    corr_figure.tight_layout()
    corr_figure.savefig(output_dir / "correlation_heatmap.png", dpi=160)
    plt.close(corr_figure)

    profile_features = [name for name in SURICATA_COMPATIBLE_FEATURES if name in numeric][:6]
    binary_target = target.map(lambda value: "benign" if value.lower() == "benign" else "attack")
    hist_figure, axes = plt.subplots(2, 3, figsize=(15, 8))
    for axis, feature in zip(axes.flat, profile_features, strict=False):
        values = np.log1p(numeric[feature].clip(lower=0))
        for class_name, color in (("benign", "#4C9F70"), ("attack", "#D1495B")):
            axis.hist(
                values[binary_target == class_name].dropna(),
                bins=40,
                alpha=0.55,
                density=True,
                label=class_name,
                color=color,
            )
        axis.set_title(feature)
        axis.set_xlabel("log1p(value)")
    axes.flat[0].legend()
    hist_figure.tight_layout()
    hist_figure.savefig(output_dir / "suricata_feature_distributions.png", dpi=160)
    plt.close(hist_figure)

    describe = numeric.describe(percentiles=[0.01, 0.25, 0.5, 0.75, 0.99]).transpose()
    report: dict[str, Any] = {
        "data_dir": str(data_dir),
        "rows": total_rows,
        "feature_count": len(numeric.columns),
        "sample_rows": len(numeric),
        "labels": dict(labels),
        "sample_missing_values": int(numeric.isna().sum().sum()),
        "sample_infinite_values": int(np.isinf(numeric.to_numpy()).sum()),
        "highest_variance_features": list(variances.head(20).index),
        "suricata_profile_features": [
            name for name in SURICATA_COMPATIBLE_FEATURES if name in numeric
        ],
        "plotted_suricata_features": profile_features,
        "sample_describe": describe.replace([np.nan, np.inf, -np.inf], None).to_dict(orient="index"),
    }
    (output_dir / "eda_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Create EDA reports and plots for clean CICIDS")
    parser.add_argument("--data-dir", type=Path, default=Path("data/clean/cicids2017"))
    parser.add_argument("--output-dir", type=Path, default=Path("reports/eda_clean"))
    parser.add_argument("--sample-rows", type=int, default=100_000)
    parser.add_argument("--random-state", type=int, default=42)
    args = parser.parse_args()
    report = build_eda(args.data_dir, args.output_dir, args.sample_rows, args.random_state)
    print(json.dumps({key: value for key, value in report.items() if key != "sample_describe"}, indent=2))


if __name__ == "__main__":
    main()
