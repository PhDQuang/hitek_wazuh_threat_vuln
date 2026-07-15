from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from training.dataset import clean_label, find_csv_files


EXPECTED_CICIDS_LABELS = {
    "BENIGN",
    "Bot",
    "DDoS",
    "DoS GoldenEye",
    "DoS Hulk",
    "DoS Slowhttptest",
    "DoS slowloris",
    "FTP-Patator",
    "Heartbleed",
    "Infiltration",
    "PortScan",
    "SSH-Patator",
    "Web Attack - Brute Force",
    "Web Attack - Sql Injection",
    "Web Attack - XSS",
}


def raw_header(path: Path) -> list[str]:
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace", newline="") as stream:
        return [value.strip() for value in next(csv.reader(stream))]


def _issue(code: str, severity: str, message: str, count: int = 1) -> dict[str, Any]:
    return {"code": code, "severity": severity, "count": count, "message": message}


def validate_dataset(data_dir: Path, chunksize: int = 100_000) -> dict[str, Any]:
    files = find_csv_files(data_dir)
    if not files:
        raise FileNotFoundError(f"No CSV files found below {data_dir.resolve()}")

    issues: list[dict[str, Any]] = []
    reference_header = raw_header(files[0])
    labels: Counter[str] = Counter()
    missing_by_column: Counter[str] = Counter()
    infinite_by_column: Counter[str] = Counter()
    non_numeric_by_column: Counter[str] = Counter()
    minimums: dict[str, float] = {}
    maximums: dict[str, float] = {}
    duplicate_hashes: set[int] = set()
    duplicate_rows = 0
    total_rows = 0
    replacement_label_rows = 0
    empty_label_rows = 0
    file_reports: list[dict[str, Any]] = []

    for csv_file in files:
        header = raw_header(csv_file)
        duplicate_headers = [name for name, count in Counter(header).items() if count > 1]
        if duplicate_headers:
            issues.append(
                _issue(
                    "duplicate_headers",
                    "error",
                    f"{csv_file.name} has duplicate headers: {duplicate_headers}",
                    len(duplicate_headers),
                )
            )
        if header != reference_header:
            issues.append(
                _issue(
                    "schema_mismatch",
                    "error",
                    f"{csv_file.name} does not have the same ordered schema as {files[0].name}",
                )
            )

        file_rows = 0
        file_duplicates = 0
        for chunk in pd.read_csv(
            csv_file,
            chunksize=chunksize,
            encoding="utf-8",
            encoding_errors="replace",
            low_memory=False,
        ):
            chunk.columns = chunk.columns.str.strip()
            if "Label" not in chunk.columns:
                issues.append(
                    _issue("missing_label_column", "error", f"{csv_file.name} has no Label column")
                )
                continue

            rows = len(chunk)
            total_rows += rows
            file_rows += rows
            raw_labels = chunk["Label"]
            empty = raw_labels.isna() | raw_labels.astype(str).str.strip().eq("")
            empty_count = int(empty.sum())
            empty_label_rows += empty_count
            replacement_label_rows += int(raw_labels.astype(str).str.contains("�", regex=False).sum())
            normalized_labels = raw_labels.map(clean_label)
            labels.update(normalized_labels[~empty].value_counts().to_dict())

            hashes = pd.util.hash_pandas_object(chunk, index=False).to_numpy(dtype=np.uint64)
            for value in hashes:
                key = int(value)
                if key in duplicate_hashes:
                    duplicate_rows += 1
                    file_duplicates += 1
                else:
                    duplicate_hashes.add(key)

            feature_frame = chunk.drop(columns=["Label"], errors="ignore")
            numeric = feature_frame.apply(pd.to_numeric, errors="coerce")
            missing_mask = feature_frame.isna()
            coerced_mask = feature_frame.notna() & numeric.isna()
            infinite_mask = pd.DataFrame(
                np.isinf(numeric.to_numpy(dtype=float, copy=False)),
                columns=numeric.columns,
                index=numeric.index,
            )
            for column in numeric.columns:
                missing_by_column[column] += int(missing_mask[column].sum())
                non_numeric_by_column[column] += int(coerced_mask[column].sum())
                infinite_by_column[column] += int(infinite_mask[column].sum())
                finite = numeric.loc[~infinite_mask[column], column].dropna()
                if not finite.empty:
                    current_min = float(finite.min())
                    current_max = float(finite.max())
                    minimums[column] = min(minimums.get(column, current_min), current_min)
                    maximums[column] = max(maximums.get(column, current_max), current_max)

        file_reports.append(
            {"file": str(csv_file), "rows": file_rows, "duplicate_rows": file_duplicates}
        )

    unknown_labels = sorted(set(labels) - EXPECTED_CICIDS_LABELS)
    missing_total = sum(missing_by_column.values())
    infinite_total = sum(infinite_by_column.values())
    non_numeric_total = sum(non_numeric_by_column.values())
    constant_columns = sorted(
        column
        for column in minimums
        if column in maximums and minimums[column] == maximums[column]
    )

    if empty_label_rows:
        issues.append(_issue("empty_labels", "error", "Rows have an empty Label", empty_label_rows))
    if unknown_labels:
        issues.append(
            _issue("unknown_labels", "error", f"Unexpected normalized labels: {unknown_labels}", len(unknown_labels))
        )
    if replacement_label_rows:
        issues.append(
            _issue(
                "label_encoding_replacement",
                "warning",
                "Label text contains Unicode replacement characters; normalize encoding before training",
                replacement_label_rows,
            )
        )
    if missing_total:
        issues.append(_issue("missing_values", "error", "Feature values are missing", missing_total))
    if infinite_total:
        issues.append(_issue("infinite_values", "error", "Feature values contain +Inf or -Inf", infinite_total))
    if non_numeric_total:
        issues.append(
            _issue("non_numeric_features", "error", "Feature columns contain non-numeric values", non_numeric_total)
        )
    if duplicate_rows:
        issues.append(_issue("duplicate_rows", "warning", "Exact duplicate rows were found", duplicate_rows))
    if constant_columns:
        issues.append(
            _issue(
                "constant_columns",
                "warning",
                f"Columns have no variance: {constant_columns}",
                len(constant_columns),
            )
        )

    error_count = sum(issue["count"] for issue in issues if issue["severity"] == "error")
    warning_count = sum(issue["count"] for issue in issues if issue["severity"] == "warning")
    return {
        "status": "clean" if error_count == 0 else "dirty",
        "data_dir": str(data_dir),
        "files": len(files),
        "rows": total_rows,
        "columns_in_raw_schema": len(reference_header),
        "labels": dict(labels),
        "error_count": error_count,
        "warning_count": warning_count,
        "issues": issues,
        "missing_by_column": {key: value for key, value in missing_by_column.items() if value},
        "infinite_by_column": {key: value for key, value in infinite_by_column.items() if value},
        "non_numeric_by_column": {
            key: value for key, value in non_numeric_by_column.items() if value
        },
        "constant_columns": constant_columns,
        "file_reports": file_reports,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Strict CICIDS dataset cleanliness validator")
    parser.add_argument("--data-dir", type=Path, default=Path("data/raw/MachineLearningCVE"))
    parser.add_argument("--chunksize", type=int, default=100_000)
    parser.add_argument("--output", type=Path, default=Path("reports/dataset_validation.json"))
    parser.add_argument(
        "--fail-on-warning", action="store_true", help="Return exit code 1 for warnings too"
    )
    args = parser.parse_args()

    report = validate_dataset(args.data_dir, args.chunksize)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    has_errors = report["error_count"] > 0
    has_blocking_warnings = args.fail_on_warning and report["warning_count"] > 0
    raise SystemExit(1 if has_errors or has_blocking_warnings else 0)


if __name__ == "__main__":
    main()
