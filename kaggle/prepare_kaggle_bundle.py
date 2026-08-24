"""Create the exact directory that should be uploaded as one private Kaggle Dataset."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).parents[1]
DEFAULT_SNAPSHOT = "20260717T055931Z"
BUNDLE_NAME = "wazuh-vulnerability-priority-benchmark"


def copy_file(source: Path, destination: Path) -> None:
    if not source.exists():
        raise FileNotFoundError(source)
    shutil.copy2(source, destination)


def main() -> None:
    parser = argparse.ArgumentParser(description="Package dataset and Kaggle benchmark scripts")
    parser.add_argument("--snapshot", default=DEFAULT_SNAPSHOT)
    parser.add_argument("--source-dataset", type=Path)
    parser.add_argument("--output-root", type=Path, default=ROOT / "kaggle_upload")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    source = args.source_dataset or (
        ROOT / "data" / "processed" / f"vulnerability_realistic_synthetic_{args.snapshot}.parquet"
    )
    bundle = args.output_root / BUNDLE_NAME
    if bundle.exists() and any(bundle.iterdir()) and not args.overwrite:
        raise FileExistsError(f"Bundle already exists: {bundle}; use --overwrite after reviewing it")
    bundle.mkdir(parents=True, exist_ok=True)
    destination_dataset = bundle / source.name
    copy_file(source, destination_dataset)
    for name in (
        "kaggle_vulnerability_benchmark.py",
        "torch_tabular_models.py",
        "wazuh_vulnerability_benchmark_kaggle.ipynb",
    ):
        copy_file(ROOT / "kaggle" / name, bundle / name)
    (bundle / "dataset-metadata.json").write_text(
        json.dumps(
            {
                "title": "Wazuh Vulnerability Priority Benchmark",
                "id": "REPLACE_WITH_YOUR_KAGGLE_USERNAME/wazuh-vulnerability-priority-benchmark",
                "licenses": [{"name": "other"}],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (bundle / "README_UPLOAD.txt").write_text(
        "Upload every file in this directory as one PRIVATE Kaggle Dataset.\n"
        "Suggested title/slug: Wazuh Vulnerability Priority Benchmark / wazuh-vulnerability-priority-benchmark\n"
        f"Dataset file: {destination_dataset.name}\n"
        "Then create a Kaggle Notebook, attach this Dataset, and follow docs/HUONG_DAN_KAGGLE_BENCHMARK.md.\n",
        encoding="utf-8",
    )
    print(bundle)
    for path in sorted(bundle.iterdir()):
        print(f"{path.name}\t{path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
