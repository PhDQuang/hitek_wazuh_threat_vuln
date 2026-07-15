from pathlib import Path

import numpy as np
import pandas as pd

from training.clean_dataset import clean_dataset
from training.dataset import SURICATA_COMPATIBLE_FEATURES, find_csv_files
from training.validate_dataset import validate_dataset


def row(label: str, duration: float, port: int) -> dict[str, object]:
    values: dict[str, object] = {
        "Destination Port": port,
        "Flow Duration": duration,
        "Total Fwd Packets": 2,
        "Total Backward Packets": 1,
        "Total Length of Fwd Packets": 200,
        "Total Length of Bwd Packets": 100,
        "Flow Bytes/s": 300_000_000 / duration,
        "Flow Packets/s": 3_000_000 / duration,
        "Down/Up Ratio": 0.5,
        "Average Packet Size": 100,
        "Avg Fwd Segment Size": 100,
        "Avg Bwd Segment Size": 100,
        "Unused Constant": 0,
        "Label": label,
    }
    assert set(SURICATA_COMPATIBLE_FEATURES) <= set(values)
    return values


def test_cleaner_repairs_non_finite_deduplicates_and_persists(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    clean_dir = tmp_path / "clean"
    raw_dir.mkdir()
    first = row("BENIGN", 10, 80)
    broken = row("DDoS", 20, 443)
    broken["Flow Bytes/s"] = np.inf
    broken["Flow Packets/s"] = np.nan
    pd.DataFrame([first, first, broken]).to_csv(raw_dir / "sample.csv", index=False)

    manifest = clean_dataset(raw_dir, clean_dir, chunksize=2)
    assert manifest["input_rows"] == 3
    assert manifest["output_rows"] == 2
    assert manifest["duplicates_removed"] == 1
    assert "Unused Constant" in manifest["dropped_columns"]
    assert manifest["rate_values_repaired"]["Flow Bytes/s"] == 1
    assert find_csv_files(clean_dir)

    validation = validate_dataset(clean_dir, chunksize=1)
    assert validation["status"] == "clean"
    assert validation["error_count"] == 0
