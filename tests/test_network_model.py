from pathlib import Path

import joblib
import pandas as pd
from sklearn.dummy import DummyClassifier

from ai_service.network_predictor import NetworkFlowPredictor
from ai_service.schemas import NetworkFlowRequest


def test_network_artifact_inference(tmp_path: Path) -> None:
    features = pd.DataFrame({"Flow Duration": [1.0, 2.0, 100.0, 120.0], "Packets": [1, 2, 80, 90]})
    target = [0, 0, 1, 1]
    estimator = DummyClassifier(strategy="prior").fit(features, target)
    artifact = {
        "artifact_version": 1,
        "model_name": "test-model",
        "model_version": "test-version",
        "task": "binary",
        "feature_names": list(features.columns),
        "classes": ["attack", "benign"],
        "decision_threshold": 0.5,
        "estimator": estimator,
    }
    path = tmp_path / "model.joblib"
    joblib.dump(artifact, path)

    predictor = NetworkFlowPredictor(path)
    response = predictor.predict(
        NetworkFlowRequest(features={"Flow Duration": 110.0, "Packets": 85})
    )
    assert response.classification in {"attack", "benign"}
    assert 0 <= response.confidence <= 1
    assert set(response.probabilities) == {"attack", "benign"}


def test_network_model_rejects_missing_features(tmp_path: Path) -> None:
    estimator = DummyClassifier(strategy="prior").fit(
        pd.DataFrame({"a": [0, 1], "b": [0, 1]}), [0, 1]
    )
    path = tmp_path / "model.joblib"
    joblib.dump(
        {
            "artifact_version": 1,
            "model_name": "test",
            "model_version": "1",
            "task": "binary",
            "feature_names": ["a", "b"],
            "classes": ["attack", "benign"],
            "decision_threshold": 0.5,
            "estimator": estimator,
        },
        path,
    )
    predictor = NetworkFlowPredictor(path)
    try:
        predictor.predict(NetworkFlowRequest(features={"a": 1}))
    except ValueError as exc:
        assert "Missing 1 model features" in str(exc)
    else:
        raise AssertionError("Missing feature must be rejected")
