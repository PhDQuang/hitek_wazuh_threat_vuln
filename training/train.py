from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import joblib
os.environ.setdefault("MPLCONFIGDIR", "/tmp/wazuh-ai-matplotlib")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler

from training.dataset import DatasetBundle, Task, load_sampled_dataset


ModelName = Literal["histgb", "random_forest", "logistic_regression"]
SplitName = Literal["random", "day"]


def build_estimator(name: ModelName, random_state: int) -> Any:
    if name == "histgb":
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "classifier",
                    HistGradientBoostingClassifier(
                        learning_rate=0.1,
                        max_iter=180,
                        max_leaf_nodes=31,
                        l2_regularization=1.0,
                        class_weight="balanced",
                        random_state=random_state,
                    ),
                ),
            ]
        )
    if name == "random_forest":
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "classifier",
                    RandomForestClassifier(
                        n_estimators=160,
                        max_depth=24,
                        min_samples_leaf=2,
                        class_weight="balanced_subsample",
                        n_jobs=-1,
                        random_state=random_state,
                    ),
                ),
            ]
        )
    return Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            (
                "classifier",
                LogisticRegression(
                    max_iter=500,
                    class_weight="balanced",
                    random_state=random_state,
                ),
            ),
        ]
    )


def split_indices(bundle: DatasetBundle, strategy: SplitName, random_state: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    indices = np.arange(len(bundle.target))
    if strategy == "day":
        friday = bundle.sources.str.startswith("Friday").to_numpy()
        thursday = bundle.sources.str.startswith("Thursday").to_numpy()
        train = indices[~friday & ~thursday]
        validation = indices[thursday]
        test = indices[friday]
        if not len(train) or not len(validation) or not len(test):
            raise ValueError("Day split requires Monday-Friday CICIDS files")
        return train, validation, test

    from sklearn.model_selection import train_test_split

    train_validation, test = train_test_split(
        indices,
        test_size=0.20,
        stratify=bundle.target,
        random_state=random_state,
    )
    train, validation = train_test_split(
        train_validation,
        test_size=0.20,
        stratify=bundle.target.iloc[train_validation],
        random_state=random_state,
    )
    return np.asarray(train), np.asarray(validation), np.asarray(test)


def evaluate(
    estimator: Any,
    features: Any,
    target: np.ndarray,
    labels: list[str],
    decision_threshold: float | None = None,
) -> tuple[dict[str, Any], np.ndarray]:
    started = time.perf_counter()
    if decision_threshold is not None and len(labels) == 2:
        positive_index = labels.index("attack") if "attack" in labels else 1
        negative_index = 1 - positive_index
        positive_probability = estimator.predict_proba(features)[:, positive_index]
        predicted = np.where(
            positive_probability >= decision_threshold, positive_index, negative_index
        )
    else:
        predicted = estimator.predict(features)
    elapsed = time.perf_counter() - started
    metrics: dict[str, Any] = {
        "rows": len(target),
        "accuracy": accuracy_score(target, predicted),
        "balanced_accuracy": balanced_accuracy_score(target, predicted),
        "macro_f1": f1_score(target, predicted, average="macro"),
        "weighted_f1": f1_score(target, predicted, average="weighted"),
        "latency_ms_per_1000_rows": elapsed * 1000 / max(len(target), 1) * 1000,
        "decision_threshold": decision_threshold,
        "classification_report": classification_report(
            target, predicted, labels=np.arange(len(labels)), target_names=labels, output_dict=True, zero_division=0
        ),
        "confusion_matrix": confusion_matrix(
            target, predicted, labels=np.arange(len(labels))
        ).tolist(),
    }
    if len(labels) == 2 and hasattr(estimator, "predict_proba"):
        positive_index = labels.index("attack") if "attack" in labels else 1
        probability = estimator.predict_proba(features)[:, positive_index]
        positive_target = (target == positive_index).astype(int)
        metrics["positive_class"] = labels[positive_index]
        metrics["roc_auc"] = roc_auc_score(positive_target, probability)
        metrics["pr_auc"] = average_precision_score(positive_target, probability)
    return metrics, predicted


def tune_binary_threshold(
    estimator: Any,
    features: Any,
    encoded_target: np.ndarray,
    labels: list[str],
) -> float:
    positive_index = labels.index("attack") if "attack" in labels else 1
    probability = estimator.predict_proba(features)[:, positive_index]
    binary_target = (encoded_target == positive_index).astype(int)
    precision, recall, thresholds = precision_recall_curve(binary_target, probability)
    if not len(thresholds):
        return 0.5
    f1_values = 2 * precision[:-1] * recall[:-1] / np.maximum(
        precision[:-1] + recall[:-1], 1e-12
    )
    return float(thresholds[int(np.argmax(f1_values))])


def main() -> None:
    parser = argparse.ArgumentParser(description="Train a reproducible CICIDS threat detector")
    parser.add_argument("--data-dir", type=Path, default=Path("data/clean/cicids2017"))
    parser.add_argument("--task", choices=["binary", "multiclass"], default="binary")
    parser.add_argument(
        "--model", choices=["histgb", "random_forest", "logistic_regression"], default="histgb"
    )
    parser.add_argument("--split", choices=["random", "day"], default="random")
    parser.add_argument("--feature-profile", choices=["full", "suricata"], default="suricata")
    parser.add_argument("--max-rows-per-class", type=int, default=100_000)
    parser.add_argument("--random-state", type=int, default=42)
    parser.add_argument("--model-dir", type=Path, default=Path("models"))
    parser.add_argument("--report-dir", type=Path, default=Path("reports"))
    parser.add_argument(
        "--promote",
        action="store_true",
        help="Also publish this artifact as models/network_flow_model.joblib",
    )
    args = parser.parse_args()

    bundle = load_sampled_dataset(
        args.data_dir,
        task=args.task,
        max_rows_per_class=args.max_rows_per_class,
        random_state=args.random_state,
        feature_profile=args.feature_profile,
    )
    train_idx, validation_idx, test_idx = split_indices(bundle, args.split, args.random_state)
    encoder = LabelEncoder().fit(bundle.target.iloc[train_idx])
    unknown_validation = set(bundle.target.iloc[validation_idx]) - set(encoder.classes_)
    unknown_test = set(bundle.target.iloc[test_idx]) - set(encoder.classes_)
    if unknown_validation or unknown_test:
        raise ValueError(
            f"Split contains classes absent from training: validation={unknown_validation}, test={unknown_test}. "
            "Use binary task for day split or random split for multiclass."
        )

    estimator = build_estimator(args.model, args.random_state)
    x_train = bundle.features.iloc[train_idx]
    y_train = encoder.transform(bundle.target.iloc[train_idx])
    fit_started = time.perf_counter()
    estimator.fit(x_train, y_train)
    fit_seconds = time.perf_counter() - fit_started

    labels = list(encoder.classes_)
    validation_target = encoder.transform(bundle.target.iloc[validation_idx])
    decision_threshold = None
    if args.task == "binary":
        decision_threshold = tune_binary_threshold(
            estimator,
            bundle.features.iloc[validation_idx],
            validation_target,
            labels,
        )
    validation_metrics, _ = evaluate(
        estimator,
        bundle.features.iloc[validation_idx],
        validation_target,
        labels,
        decision_threshold,
    )
    test_target = encoder.transform(bundle.target.iloc[test_idx])
    test_metrics, test_predicted = evaluate(
        estimator,
        bundle.features.iloc[test_idx],
        test_target,
        labels,
        decision_threshold,
    )

    version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    args.model_dir.mkdir(parents=True, exist_ok=True)
    args.report_dir.mkdir(parents=True, exist_ok=True)
    model_path = args.model_dir / (
        f"cicids_clean_{args.feature_profile}_{args.task}_{args.model}_{version}.joblib"
    )
    latest_path = args.model_dir / "network_flow_model.joblib"
    artifact = {
        "artifact_version": 1,
        "model_name": args.model,
        "model_version": version,
        "task": args.task,
        "feature_profile": args.feature_profile,
        "feature_names": list(bundle.features.columns),
        "classes": list(encoder.classes_),
        "decision_threshold": decision_threshold,
        "estimator": estimator,
    }
    joblib.dump(artifact, model_path)
    if args.promote:
        joblib.dump(artifact, latest_path)

    report = {
        "model": args.model,
        "model_version": version,
        "task": args.task,
        "feature_profile": args.feature_profile,
        "split": args.split,
        "fit_seconds": fit_seconds,
        "feature_count": len(bundle.features.columns),
        "decision_threshold": decision_threshold,
        "sample_class_distribution": bundle.target.value_counts().to_dict(),
        "split_rows": {
            "train": len(train_idx), "validation": len(validation_idx), "test": len(test_idx)
        },
        "validation": validation_metrics,
        "test": test_metrics,
        "artifact": str(model_path),
        "promoted_artifact": str(latest_path) if args.promote else None,
    }
    report_path = args.report_dir / (
        f"metrics_clean_{args.feature_profile}_{args.task}_{args.model}_{args.split}_{version}.json"
    )
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.promote:
        (args.report_dir / "latest_metrics.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    figure, axis = plt.subplots(figsize=(7, 6))
    ConfusionMatrixDisplay.from_predictions(
        test_target,
        test_predicted,
        display_labels=encoder.classes_,
        normalize="true",
        cmap="Blues",
        ax=axis,
        values_format=".2f",
    )
    axis.set_title(
        f"{args.model} – {args.feature_profile} features – {args.task} – {args.split} split"
    )
    figure.tight_layout()
    confusion_path = args.report_dir / (
        f"confusion_clean_{args.feature_profile}_{args.task}_{args.model}_{args.split}_{version}.png"
    )
    figure.savefig(confusion_path, dpi=160)
    if args.promote:
        figure.savefig(args.report_dir / "confusion_matrix.png", dpi=160)
    plt.close(figure)

    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
