from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from kaggle.kaggle_vulnerability_benchmark import (
    BINARY_FEATURES,
    CATEGORICAL_FEATURES,
    FEATURES,
    NUMERIC_FEATURES,
    make_or_load_split,
    prepare_frame,
)


def _frame() -> pd.DataFrame:
    rows = 24
    frame = pd.DataFrame(
        {
            "finding_id": [f"finding-{index}" for index in range(rows)],
            "cve_id": [f"SYN-{index // 2:03d}" for index in range(rows)],
            "priority": ["P1", "P2", "P3", "P4"] * 6,
            "label_source": ["synthetic_policy_realistic"] * rows,
            "label_version": ["realistic-synthetic-v2"] * rows,
        }
    )
    for index, column in enumerate(NUMERIC_FEATURES):
        frame[column] = np.arange(rows, dtype=float) + index
    for column in BINARY_FEATURES:
        frame[column] = [True, False] * (rows // 2)
    for column in CATEGORICAL_FEATURES:
        frame[column] = ["category-a", "category-b"] * (rows // 2)
    return frame


def test_kaggle_split_manifest_is_reused_and_cve_disjoint(tmp_path: Path) -> None:
    frame = prepare_frame(_frame())
    manifest = tmp_path / "split_manifest.parquet"
    first = make_or_load_split(frame, manifest, random_state=9)
    second = make_or_load_split(frame, manifest, random_state=99)
    pd.testing.assert_series_equal(first, second)
    cves = [set(frame.loc[first.eq(name), "cve_id"]) for name in ("train", "validation", "test")]
    assert cves[0].isdisjoint(cves[1])
    assert cves[0].isdisjoint(cves[2])
    assert cves[1].isdisjoint(cves[2])
    assert set(FEATURES).issubset(frame)
