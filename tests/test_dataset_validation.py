from pathlib import Path

import pandas as pd

from training.validate_dataset import validate_dataset


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    pd.DataFrame(rows).to_csv(path, index=False)


def test_clean_dataset_passes(tmp_path: Path) -> None:
    write_csv(
        tmp_path / "clean.csv",
        [
            {"Flow Duration": 10, "Packets": 2, "Label": "BENIGN"},
            {"Flow Duration": 20, "Packets": 5, "Label": "DDoS"},
        ],
    )
    report = validate_dataset(tmp_path, chunksize=1)
    assert report["status"] == "clean"
    assert report["error_count"] == 0


def test_dirty_dataset_reports_root_causes(tmp_path: Path) -> None:
    write_csv(
        tmp_path / "dirty.csv",
        [
            {"Flow Duration": 10, "Packets": 2, "Label": "BENIGN"},
            {"Flow Duration": float("inf"), "Packets": "bad", "Label": "UNKNOWN"},
            {"Flow Duration": None, "Packets": 4, "Label": "DDoS"},
        ],
    )
    report = validate_dataset(tmp_path, chunksize=2)
    codes = {issue["code"] for issue in report["issues"]}
    assert report["status"] == "dirty"
    assert {"missing_values", "infinite_values", "non_numeric_features", "unknown_labels"} <= codes


def test_duplicate_rows_are_warning_not_error(tmp_path: Path) -> None:
    rows = [
        {"Flow Duration": 10, "Packets": 2, "Label": "BENIGN"},
        {"Flow Duration": 10, "Packets": 2, "Label": "BENIGN"},
    ]
    write_csv(tmp_path / "duplicate.csv", rows)
    report = validate_dataset(tmp_path, chunksize=1)
    assert report["status"] == "clean"
    assert any(issue["code"] == "duplicate_rows" for issue in report["issues"])
