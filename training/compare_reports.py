import argparse
import csv
import json
from pathlib import Path
from typing import Any


def report_row(path: Path) -> dict[str, Any]:
    report = json.loads(path.read_text(encoding="utf-8"))
    test = report["test"]
    attack = test["classification_report"].get("attack", {})
    return {
        "report": path.name,
        "dataset": "clean" if path.name.startswith("metrics_clean_") else "raw",
        "model": report["model"],
        "feature_profile": report.get("feature_profile", "full"),
        "task": report["task"],
        "split": report["split"],
        "train_rows": report["split_rows"]["train"],
        "test_rows": report["split_rows"]["test"],
        "accuracy": test["accuracy"],
        "balanced_accuracy": test["balanced_accuracy"],
        "macro_f1": test["macro_f1"],
        "attack_precision": attack.get("precision"),
        "attack_recall": attack.get("recall"),
        "attack_f1": attack.get("f1-score"),
        "pr_auc": test.get("pr_auc"),
        "roc_auc": test.get("roc_auc"),
        "latency_ms_per_1000_rows": test["latency_ms_per_1000_rows"],
        "decision_threshold": report.get("decision_threshold"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build CSV and Markdown experiment summaries")
    parser.add_argument("--report-dir", type=Path, default=Path("reports"))
    args = parser.parse_args()
    paths = sorted(args.report_dir.glob("metrics_*.json"))
    if not paths:
        raise FileNotFoundError(f"No metrics reports found in {args.report_dir}")
    rows = [report_row(path) for path in paths]

    csv_path = args.report_dir / "experiment_summary.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    headers = [
        "dataset", "features", "model", "split", "test rows", "accuracy", "balanced accuracy",
        "macro F1", "attack precision", "attack recall", "PR-AUC", "threshold",
    ]
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join(["---"] * len(headers)) + "|",
    ]
    for row in rows:
        values = [
            row["dataset"], row["feature_profile"], row["model"], row["split"], str(row["test_rows"]),
            f"{row['accuracy']:.4f}", f"{row['balanced_accuracy']:.4f}",
            f"{row['macro_f1']:.4f}", f"{row['attack_precision']:.4f}",
            f"{row['attack_recall']:.4f}", f"{row['pr_auc']:.4f}",
            "default" if row["decision_threshold"] is None else f"{row['decision_threshold']:.6f}",
        ]
        lines.append("| " + " | ".join(values) + " |")
    (args.report_dir / "experiment_summary.md").write_text(
        "# Experiment summary\n\n" + "\n".join(lines) + "\n", encoding="utf-8"
    )
    print(f"Wrote {csv_path} and {args.report_dir / 'experiment_summary.md'}")


if __name__ == "__main__":
    main()
