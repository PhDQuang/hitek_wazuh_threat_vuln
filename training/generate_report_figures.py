"""Generate reproducible figures used by the experimental report."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", "/tmp/wazuh-ai-matplotlib")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch


REPORTS_DIR = Path("reports")
OUTPUT_DIR = Path("docs/report_assets/generated")
COLORS = {
    "blue": "#2563EB",
    "cyan": "#0891B2",
    "green": "#059669",
    "orange": "#D97706",
    "red": "#DC2626",
    "purple": "#7C3AED",
    "gray": "#64748B",
    "light": "#E2E8F0",
    "ink": "#0F172A",
}


def _style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.titlesize": 14,
            "axes.titleweight": "bold",
            "axes.labelcolor": COLORS["ink"],
            "axes.edgecolor": COLORS["light"],
            "axes.grid": True,
            "grid.alpha": 0.2,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
        }
    )


def _save(fig: plt.Figure, filename: str) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_DIR / filename, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def cleaning_summary() -> None:
    manifest = json.loads(Path("data/clean/cicids2017/manifest.json").read_text())
    raw = int(manifest["input_rows"])
    clean = int(manifest["output_rows"])
    removed = int(manifest["duplicates_removed"])

    fig, ax = plt.subplots(figsize=(9, 4.8))
    bars = ax.bar(
        ["Dữ liệu thô", "Dòng trùng đã loại", "Dữ liệu sạch"],
        [raw, removed, clean],
        color=[COLORS["blue"], COLORS["orange"], COLORS["green"]],
        width=0.6,
    )
    ax.set_title("Kết quả làm sạch CICIDS2017")
    ax.set_ylabel("Số dòng")
    ax.ticklabel_format(axis="y", style="plain")
    ax.spines[["top", "right"]].set_visible(False)
    for bar, value in zip(bars, [raw, removed, clean], strict=True):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            value + raw * 0.025,
            f"{value:,}\n({value / raw:.1%})",
            ha="center",
            va="bottom",
            fontweight="bold",
        )
    ax.set_ylim(0, raw * 1.17)
    fig.text(
        0.5,
        -0.01,
        "Sau cleaning: 0 missing, 0 Infinity, 0 duplicate, 0 lỗi và 0 cảnh báo.",
        ha="center",
        color=COLORS["gray"],
    )
    _save(fig, "dataset_cleaning_summary.png")


def model_comparison() -> None:
    frame = pd.read_csv(REPORTS_DIR / "experiment_summary.csv")
    selected = frame[
        (frame["dataset"] == "clean")
        & (frame["feature_profile"] == "suricata")
        & (frame["split"] == "random")
    ].copy()
    order = ["logistic_regression", "random_forest", "histgb"]
    selected["model"] = pd.Categorical(selected["model"], order, ordered=True)
    selected = selected.sort_values("model")
    labels = ["Logistic\nRegression", "Random\nForest", "HistGradient\nBoosting"]
    metrics = [
        ("accuracy", "Accuracy", COLORS["blue"]),
        ("macro_f1", "Macro-F1", COLORS["purple"]),
        ("attack_recall", "Attack recall", COLORS["green"]),
    ]
    x = np.arange(len(selected))
    width = 0.24
    fig, ax = plt.subplots(figsize=(10, 5.2))
    for index, (column, label, color) in enumerate(metrics):
        bars = ax.bar(x + (index - 1) * width, selected[column], width, label=label, color=color)
        for bar in bars:
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 0.012,
                f"{bar.get_height():.3f}",
                ha="center",
                va="bottom",
                fontsize=8,
                rotation=90,
            )
    ax.set_title("So sánh model trên dữ liệu sạch – 12 feature Suricata")
    ax.set_ylabel("Điểm trên test set")
    ax.set_xticks(x, labels)
    ax.set_ylim(0.70, 1.035)
    ax.legend(loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, "clean_model_comparison.png")


def generalization_gap() -> None:
    frame = pd.read_csv(REPORTS_DIR / "experiment_summary.csv")
    selected = frame[
        (frame["dataset"] == "clean")
        & (frame["feature_profile"] == "suricata")
        & (frame["model"] == "histgb")
    ].set_index("split")
    names = ["Accuracy", "Balanced\naccuracy", "Macro-F1", "Attack recall", "PR-AUC"]
    columns = ["accuracy", "balanced_accuracy", "macro_f1", "attack_recall", "pr_auc"]
    random_values = [float(selected.loc["random", column]) for column in columns]
    day_values = [float(selected.loc["day", column]) for column in columns]
    x = np.arange(len(columns))
    width = 0.36
    fig, ax = plt.subplots(figsize=(10, 5.2))
    random_bars = ax.bar(x - width / 2, random_values, width, label="Random split", color=COLORS["blue"])
    day_bars = ax.bar(x + width / 2, day_values, width, label="Day split", color=COLORS["orange"])
    for bars in (random_bars, day_bars):
        for bar in bars:
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 0.012,
                f"{bar.get_height():.3f}",
                ha="center",
                fontsize=8,
            )
    ax.set_title("Khoảng cách tổng quát hóa của HistGradientBoosting")
    ax.set_ylabel("Điểm trên test set")
    ax.set_xticks(x, names)
    ax.set_ylim(0, 1.08)
    ax.legend(loc="lower left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.text(
        0.5,
        -0.02,
        "Day split kiểm tra trên ngày/tấn công chưa xuất hiện trong train và phản ánh distribution shift.",
        ha="center",
        color=COLORS["gray"],
    )
    _save(fig, "histgb_generalization_gap.png")


def model_efficiency() -> None:
    frame = pd.read_csv(REPORTS_DIR / "experiment_summary.csv")
    selected = frame[
        (frame["dataset"] == "clean")
        & (frame["feature_profile"] == "suricata")
        & (frame["split"] == "random")
    ].copy()
    order = ["logistic_regression", "random_forest", "histgb"]
    selected["model"] = pd.Categorical(selected["model"], order, ordered=True)
    selected = selected.sort_values("model")
    artifact_sizes = {
        "logistic_regression": Path(
            "models/cicids_clean_suricata_binary_logistic_regression_20260714T124955Z.joblib"
        ).stat().st_size
        / 1024**2,
        "random_forest": Path(
            "models/cicids_clean_suricata_binary_random_forest_20260714T124958Z.joblib"
        ).stat().st_size
        / 1024**2,
        "histgb": Path(
            "models/cicids_clean_suricata_binary_histgb_20260714T125100Z.joblib"
        ).stat().st_size
        / 1024**2,
    }
    labels = ["Logistic\nRegression", "Random\nForest", "HistGradient\nBoosting"]
    sizes = [artifact_sizes[str(value)] for value in selected["model"]]
    latency = selected["latency_ms_per_1000_rows"].astype(float).tolist()
    x = np.arange(3)
    fig, left = plt.subplots(figsize=(9.5, 5))
    right = left.twinx()
    size_bars = left.bar(x - 0.18, sizes, 0.36, color=COLORS["purple"], label="Artifact (MB)")
    latency_bars = right.bar(x + 0.18, latency, 0.36, color=COLORS["cyan"], label="Latency (ms/1.000 dòng)")
    left.set_title("Chi phí triển khai của các model 12-feature")
    left.set_ylabel("Kích thước artifact (MB)", color=COLORS["purple"])
    right.set_ylabel("Độ trễ test (ms/1.000 dòng)", color=COLORS["cyan"])
    left.set_xticks(x, labels)
    left.grid(False)
    right.grid(False)
    for bars, axis in ((size_bars, left), (latency_bars, right)):
        for bar in bars:
            axis.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + axis.get_ylim()[1] * 0.025,
                f"{bar.get_height():.2f}",
                ha="center",
                fontsize=9,
                fontweight="bold",
            )
    handles = [size_bars, latency_bars]
    left.legend(handles, [item.get_label() for item in handles], loc="upper left")
    left.spines["top"].set_visible(False)
    right.spines["top"].set_visible(False)
    _save(fig, "model_efficiency.png")


def architecture_diagram() -> None:
    fig, ax = plt.subplots(figsize=(13, 7.2))
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 8)
    ax.axis("off")

    def box(x: float, y: float, width: float, height: float, title: str, detail: str, color: str) -> None:
        patch = FancyBboxPatch(
            (x, y), width, height,
            boxstyle="round,pad=0.03,rounding_size=0.12",
            linewidth=1.5, edgecolor=color, facecolor=f"{color}12",
        )
        ax.add_patch(patch)
        ax.text(x + width / 2, y + height * 0.66, title, ha="center", va="center", fontweight="bold", color=COLORS["ink"], fontsize=10)
        ax.text(x + width / 2, y + height * 0.30, detail, ha="center", va="center", color=COLORS["gray"], fontsize=8)

    def arrow(x1: float, y1: float, x2: float, y2: float, label: str = "") -> None:
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops={"arrowstyle": "->", "lw": 1.6, "color": COLORS["gray"]})
        if label:
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.16, label, ha="center", fontsize=7.5, color=COLORS["gray"], bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})

    ax.text(6.5, 7.65, "Kiến trúc tích hợp AI với Wazuh", ha="center", fontsize=16, fontweight="bold", color=COLORS["ink"])
    ax.text(6.5, 7.28, "Đường liền: đã triển khai trong prototype · Nhánh vulnerability: thiết kế tiếp theo", ha="center", fontsize=9, color=COLORS["gray"])

    box(0.3, 4.9, 2.1, 1.25, "Wazuh Agent", "OS logs · FIM · Auditd", COLORS["blue"])
    box(0.3, 2.8, 2.1, 1.25, "Suricata", "EVE JSON flow events", COLORS["cyan"])
    box(3.0, 4.9, 2.2, 1.25, "alerts.json Reader", "tail · normalize · spool · dedup", COLORS["purple"])
    box(3.0, 2.8, 2.2, 1.25, "Feature Builder", "EVE → 12 flow features", COLORS["purple"])
    box(5.9, 4.9, 2.3, 1.25, "Alert Analysis API", "mock scorer / Predictor interface", COLORS["orange"])
    box(5.9, 2.8, 2.3, 1.25, "Network Threat API", "HistGradientBoosting", COLORS["green"])
    box(8.9, 3.85, 2.0, 1.25, "ai-results.json", "JSON Lines · wazuh_ai", COLORS["blue"])
    box(11.05, 3.72, 1.75, 1.5, "Wazuh", "AI rules\nIndexer · Dashboard", COLORS["blue"])

    arrow(2.4, 5.52, 3.0, 5.52)
    arrow(2.4, 3.42, 3.0, 3.42)
    arrow(5.2, 5.52, 5.9, 5.52, "POST alert")
    arrow(5.2, 3.42, 5.9, 3.42, "POST flow")
    arrow(8.2, 5.52, 8.9, 4.75)
    arrow(8.2, 3.42, 8.9, 4.18)
    arrow(10.9, 4.48, 11.05, 4.48)

    box(2.2, 0.45, 2.2, 1.15, "Syscollector", "Package · OS · asset inventory", COLORS["gray"])
    box(5.05, 0.45, 2.45, 1.15, "Wazuh VD + CTI", "CVE/package matching giữ nguyên", COLORS["gray"])
    box(8.2, 0.45, 2.65, 1.15, "Vulnerability AI (đề xuất)", "CVSS · EPSS · KEV · asset context", COLORS["red"])
    arrow(4.4, 1.02, 5.05, 1.02)
    arrow(7.5, 1.02, 8.2, 1.02)
    arrow(9.52, 1.60, 11.8, 3.72, "priority score")

    _save(fig, "wazuh_ai_architecture.png")


def main() -> None:
    _style()
    cleaning_summary()
    model_comparison()
    generalization_gap()
    model_efficiency()
    architecture_diagram()
    print(f"Generated report figures in {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
