import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from training.dataset import clean_label


def inspect_file(csv_file: Path, chunksize: int) -> dict[str, Any]:
    rows = 0
    labels: Counter[str] = Counter()
    missing = 0
    infinite = 0
    columns: list[str] = []

    for chunk in pd.read_csv(
        csv_file, chunksize=chunksize, encoding_errors="replace", low_memory=False
    ):
        chunk.columns = chunk.columns.str.strip()
        if not columns:
            columns = list(chunk.columns)
        rows += len(chunk)
        labels.update(chunk["Label"].map(clean_label).value_counts().to_dict())
        numeric = chunk.drop(columns=["Label"], errors="ignore").apply(
            pd.to_numeric, errors="coerce"
        )
        missing += int(numeric.isna().sum().sum())
        infinite += int(np.isinf(numeric.to_numpy(dtype=float, copy=False)).sum())

    return {
        "file": str(csv_file),
        "rows": rows,
        "columns": len(columns),
        "duplicate_column_names": len(columns) - len(set(columns)),
        "missing_numeric_values": missing,
        "infinite_numeric_values": infinite,
        "labels": dict(labels),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect all CICIDS CSV files in chunks")
    parser.add_argument("--data-dir", type=Path, default=Path("data/raw/MachineLearningCVE"))
    parser.add_argument("--chunksize", type=int, default=100_000)
    parser.add_argument("--output", type=Path, default=Path("reports/dataset_report.json"))
    args = parser.parse_args()

    reports = [inspect_file(path, args.chunksize) for path in sorted(args.data_dir.rglob("*.csv"))]
    if not reports:
        raise FileNotFoundError(f"No CSV files found below {args.data_dir.resolve()}")
    total_labels: Counter[str] = Counter()
    for report in reports:
        total_labels.update(report["labels"])
    result = {
        "data_dir": str(args.data_dir),
        "total_rows": sum(report["rows"] for report in reports),
        "labels": dict(total_labels),
        "files": reports,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
