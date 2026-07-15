from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

from training.dataset import clean_label


def sample_rows(csv_path: Path, rows_per_class: int) -> list[tuple[pd.Series, str]]:
    selected: dict[str, list[pd.Series]] = {"benign": [], "attack": []}
    for chunk in pd.read_csv(csv_path, chunksize=100_000, encoding_errors="replace", low_memory=False):
        chunk.columns = chunk.columns.str.strip()
        chunk = chunk.loc[:, ~chunk.columns.duplicated()]
        clean = chunk["Label"].map(clean_label)
        targets = clean.map(lambda value: "benign" if value.lower() == "benign" else "attack")
        for target in selected:
            needed = rows_per_class - len(selected[target])
            if needed > 0:
                matches = chunk.loc[targets == target].head(needed)
                selected[target].extend(row for _, row in matches.iterrows())
        if all(len(values) >= rows_per_class for values in selected.values()):
            break
    return [(row, target) for target, values in selected.items() for row in values]


def feature_payload(row: pd.Series) -> dict[str, float | None]:
    features: dict[str, float | None] = {}
    for name, value in row.drop(labels=["Label"], errors="ignore").items():
        numeric = pd.to_numeric(value, errors="coerce")
        features[str(name).strip()] = (
            None if pd.isna(numeric) or np.isinf(float(numeric)) else float(numeric)
        )
    return features


def wazuh_result(prediction: dict[str, Any], expected: str, sequence: int) -> dict[str, Any]:
    predicted = str(prediction["classification"])
    is_attack = bool(prediction["is_attack"])
    classification = "malicious" if is_attack else "benign"
    score = round(float(prediction["confidence"]) * 100) if is_attack else round(
        (1.0 - float(prediction["confidence"])) * 100
    )
    return {
        "integration": "wazuh_ai",
        "event_type": "ai_alert_analysis",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "agent": {"id": "000", "name": "cicids-replay", "ip": "127.0.0.1"},
        "original_alert": {
            "rule_id": "100499",
            "rule_level": 0,
            "rule_description": f"CICIDS replay flow #{sequence}, expected={expected}",
        },
        "ai": {
            "service": prediction["service"],
            "alert_id": prediction["event_id"],
            "original_rule_id": "100499",
            "agent_name": "cicids-replay",
            "classification": classification,
            "risk_score": max(0, min(score, 100)),
            "confidence": prediction["confidence"],
            "attack_type": predicted,
            "explanation": [
                f"Network-flow model predicted {predicted}; CICIDS expected label is {expected}"
            ],
            "recommended_action": (
                "Investigate the source and destination flow" if is_attack else "Continue monitoring"
            ),
            "model_name": prediction["model_name"],
            "model_version": prediction["model_version"],
            "probabilities": prediction["probabilities"],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay CICIDS flows through the AI API into Wazuh")
    parser.add_argument(
        "--csv",
        type=Path,
        default=Path("data/raw/MachineLearningCVE/Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv"),
    )
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000/api/v1/analyze/network-flow",
    )
    parser.add_argument("--output", type=Path, default=Path("/var/ossec/logs/ai/ai-results.json"))
    parser.add_argument("--rows-per-class", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args()

    rows = sample_rows(args.csv, args.rows_per_class)
    if not rows:
        raise RuntimeError(f"No replay rows found in {args.csv}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with requests.Session() as session, args.output.open("a", encoding="utf-8") as output:
        for sequence, (row, expected) in enumerate(rows, start=1):
            response = session.post(
                args.api_url,
                json={
                    "source": args.csv.name,
                    "features": feature_payload(row),
                    "raw_event": {"expected_class": expected},
                },
                timeout=args.timeout,
            )
            response.raise_for_status()
            result = wazuh_result(response.json(), expected, sequence)
            output.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
            print(
                f"flow={sequence} expected={expected} predicted={result['ai']['attack_type']} "
                f"confidence={result['ai']['confidence']:.4f}"
            )


if __name__ == "__main__":
    main()
