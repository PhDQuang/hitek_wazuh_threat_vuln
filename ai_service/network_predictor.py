from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from ai_service.schemas import NetworkFlowRequest, NetworkFlowResponse


class NetworkFlowPredictor:
    """Inference adapter for artifacts exported by training.train."""

    def __init__(self, artifact_path: Path) -> None:
        artifact: dict[str, Any] = joblib.load(artifact_path)
        if artifact.get("artifact_version") != 1:
            raise ValueError("Unsupported network model artifact version")
        self.name = str(artifact["model_name"])
        self.version = str(artifact["model_version"])
        self.task = str(artifact["task"])
        self.feature_profile = str(artifact.get("feature_profile", "full"))
        self.feature_names = [str(value) for value in artifact["feature_names"]]
        self.classes = [str(value) for value in artifact["classes"]]
        self.decision_threshold = artifact.get("decision_threshold")
        self._estimator: Any = artifact["estimator"]

    def predict(self, request: NetworkFlowRequest) -> NetworkFlowResponse:
        missing = [name for name in self.feature_names if name not in request.features]
        if missing:
            preview = ", ".join(missing[:5])
            raise ValueError(f"Missing {len(missing)} model features, including: {preview}")

        row = pd.DataFrame(
            [[request.features.get(name) for name in self.feature_names]],
            columns=self.feature_names,
        )
        probabilities = {label: 0.0 for label in self.classes}
        if hasattr(self._estimator, "predict_proba"):
            values = self._estimator.predict_proba(row)[0]
            probabilities = {
                label: float(values[index]) for index, label in enumerate(self.classes)
            }
            if self.decision_threshold is not None and set(self.classes) == {"attack", "benign"}:
                classification = (
                    "attack"
                    if probabilities["attack"] >= float(self.decision_threshold)
                    else "benign"
                )
            else:
                classification = self.classes[int(values.argmax())]
        else:
            encoded = int(self._estimator.predict(row)[0])
            if not 0 <= encoded < len(self.classes):
                raise ValueError(f"Model returned invalid encoded class: {encoded}")
            classification = self.classes[encoded]
            probabilities[classification] = 1.0
        confidence = probabilities[classification]

        event_id = request.event_id or self._event_id(request)
        return NetworkFlowResponse(
            event_id=event_id,
            classification=classification,
            is_attack=classification != "benign",
            confidence=confidence,
            probabilities=probabilities,
            model_name=self.name,
            model_version=self.version,
        )

    @staticmethod
    def _event_id(request: NetworkFlowRequest) -> str:
        serialized = json.dumps(
            {"source": request.source, "features": request.features},
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:20]
