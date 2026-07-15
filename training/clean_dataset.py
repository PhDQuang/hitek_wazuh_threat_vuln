from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from training.dataset import SURICATA_COMPATIBLE_FEATURES, clean_label, find_csv_files


def detect_constant_columns(files: list[Path], chunksize: int) -> list[str]:
    minimums: dict[str, float] = {}
    maximums: dict[str, float] = {}
    for csv_file in files:
        for chunk in pd.read_csv(csv_file, chunksize=chunksize, encoding_errors="replace", low_memory=False):
            chunk.columns = chunk.columns.str.strip()
            numeric = chunk.drop(columns=["Label"], errors="ignore").apply(
                pd.to_numeric, errors="coerce"
            )
            numeric = numeric.replace([np.inf, -np.inf], np.nan)
            for column in numeric.columns:
                values = numeric[column].dropna()
                if values.empty:
                    continue
                current_min = float(values.min())
                current_max = float(values.max())
                minimums[column] = min(minimums.get(column, current_min), current_min)
                maximums[column] = max(maximums.get(column, current_max), current_max)
    return sorted(
        column for column in minimums if minimums[column] == maximums.get(column)
    )


def repair_rate_columns(frame: pd.DataFrame) -> dict[str, int]:
    repaired: dict[str, int] = {}
    duration = frame["Flow Duration"]
    duration_valid = duration > 0
    replacements = {
        "Flow Bytes/s": (
            frame["Total Length of Fwd Packets"] + frame["Total Length of Bwd Packets"]
        )
        * 1_000_000
        / duration.where(duration_valid),
        "Flow Packets/s": (
            frame["Total Fwd Packets"] + frame["Total Backward Packets"]
        )
        * 1_000_000
        / duration.where(duration_valid),
    }
    for column, calculated in replacements.items():
        invalid = ~np.isfinite(frame[column]) | frame[column].isna()
        repaired[column] = int(invalid.sum())
        frame.loc[invalid, column] = calculated.loc[invalid].fillna(0.0)
    return repaired


def clean_dataset(
    input_dir: Path,
    output_dir: Path,
    chunksize: int = 100_000,
    overwrite: bool = False,
) -> dict[str, Any]:
    files = find_csv_files(input_dir)
    if not files:
        raise FileNotFoundError(f"No CSV files found below {input_dir.resolve()}")
    output_dir.mkdir(parents=True, exist_ok=True)
    existing = list(output_dir.glob("*.csv.gz"))
    if existing and not overwrite:
        raise FileExistsError(
            f"Clean output already exists in {output_dir}; pass --overwrite to replace it"
        )
    if overwrite:
        for path in existing:
            path.unlink()

    constant_columns = detect_constant_columns(files, chunksize)
    dropped_columns = sorted(
        (set(constant_columns) - set(SURICATA_COMPATIBLE_FEATURES))
        | {"Fwd Header Length.1"}
    )
    seen_hashes: set[int] = set()
    class_counts: Counter[str] = Counter()
    input_rows = 0
    output_rows = 0
    duplicates_removed = 0
    rows_dropped_missing = 0
    repaired_rates: Counter[str] = Counter()
    feature_names: list[str] = []
    output_files: list[str] = []

    for csv_file in files:
        output_path = output_dir / f"{csv_file.name.removesuffix('.gz').removesuffix('.csv')}.clean.csv.gz"
        wrote_header = False
        for chunk in pd.read_csv(csv_file, chunksize=chunksize, encoding_errors="replace", low_memory=False):
            input_rows += len(chunk)
            chunk.columns = chunk.columns.str.strip()
            labels = chunk.pop("Label").map(clean_label)
            numeric = chunk.apply(pd.to_numeric, errors="coerce")
            numeric = numeric.drop(columns=dropped_columns, errors="ignore")
            numeric = numeric.replace([np.inf, -np.inf], np.nan)
            repaired_rates.update(repair_rate_columns(numeric))

            valid = numeric.notna().all(axis=1) & labels.notna() & labels.ne("")
            rows_dropped_missing += int((~valid).sum())
            numeric = numeric.loc[valid].copy()
            labels = labels.loc[valid]
            numeric["Label"] = labels

            hashes = pd.util.hash_pandas_object(numeric, index=False).to_numpy(dtype=np.uint64)
            keep = np.ones(len(numeric), dtype=bool)
            for index, value in enumerate(hashes):
                key = int(value)
                if key in seen_hashes:
                    keep[index] = False
                    duplicates_removed += 1
                else:
                    seen_hashes.add(key)
            clean_chunk = numeric.loc[keep]
            if clean_chunk.empty:
                continue
            clean_chunk.to_csv(
                output_path,
                mode="a",
                index=False,
                header=not wrote_header,
                compression="gzip",
            )
            wrote_header = True
            output_rows += len(clean_chunk)
            class_counts.update(clean_chunk["Label"].value_counts().to_dict())
            if not feature_names:
                feature_names = [name for name in clean_chunk.columns if name != "Label"]
        if wrote_header:
            output_files.append(str(output_path))

    manifest = {
        "dataset": "CICIDS2017 cleaned",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "input_dir": str(input_dir),
        "output_dir": str(output_dir),
        "input_rows": input_rows,
        "output_rows": output_rows,
        "duplicates_removed": duplicates_removed,
        "rows_dropped_missing": rows_dropped_missing,
        "rate_values_repaired": dict(repaired_rates),
        "dropped_columns": dropped_columns,
        "feature_count": len(feature_names),
        "feature_names": feature_names,
        "labels": dict(class_counts),
        "output_files": output_files,
        "profiles": {
            "cicids_full": {
                "features": feature_names,
                "wazuh_compatible": False,
                "reason": "CICFlowMeter statistics are not present in ordinary Wazuh alerts",
            },
            "suricata_flow": {
                "features": SURICATA_COMPATIBLE_FEATURES,
                "wazuh_compatible": True,
                "requires": "Suricata EVE flow events collected by Wazuh",
                "semantic_note": "Byte counters are an approximation of CICFlowMeter directional lengths",
            },
        },
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a persisted clean CICIDS dataset")
    parser.add_argument("--input-dir", type=Path, default=Path("data/raw/MachineLearningCVE"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/clean/cicids2017"))
    parser.add_argument("--chunksize", type=int, default=100_000)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    manifest = clean_dataset(args.input_dir, args.output_dir, args.chunksize, args.overwrite)
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
