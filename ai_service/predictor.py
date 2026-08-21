import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, cast

from ai_service.schemas import Classification, WazuhAlertRequest


@dataclass(frozen=True, slots=True)
class PredictionResult:
    classification: Classification
    risk_score: int
    confidence: float
    attack_type: str
    explanation: list[str]
    recommended_action: str


class Predictor(Protocol):
    """Interface implemented by mock and trained model predictors."""

    name: str
    version: str

    def predict(self, alert: WazuhAlertRequest) -> PredictionResult:
        """Return a prediction for one normalized Wazuh alert."""
        ...


def _alert_signals(alert: WazuhAlertRequest) -> dict[str, bool]:
    description = (alert.rule_description or "").lower()
    full_log = (alert.full_log or "").lower()
    groups = {group.lower() for group in alert.rule_groups}
    combined = f"{description} {full_log}"

    return {
        "sudo": "sudo" in combined,
        "account_creation": any(
            value in combined
            for value in ("new user", "useradd", "account created", "user created")
        ),
        "ssh_failure": (
            ("ssh" in combined or "sshd" in groups)
            and any(
                value in combined
                for value in ("failed", "failure", "invalid user", "authentication error")
            )
        ) or "authentication_failed" in groups,
        "brute_force": any(
            value in combined for value in ("brute force", "brute-force", "multiple failed")
        ),
        "fim": bool(
            groups.intersection({"syscheck", "fim", "ossec"})
            and any(value in combined for value in ("file", "integrity", "modified", "deleted", "added"))
        ) or "syscheck" in groups or "fim" in groups,
    }


def _classification_for_score(score: int) -> Classification:
    if score >= 80:
        return "malicious"
    if score >= 50:
        return "suspicious"
    return "benign"


def _action_for_classification(classification: Classification) -> str:
    if classification == "malicious":
        return "Investigate immediately and consider isolating the endpoint."
    if classification == "suspicious":
        return "Review related alerts and verify whether the activity was authorized."
    return "Store the event and continue monitoring."


class MockPredictor:
    """Deterministic rule-based scorer used until a trained model is available."""

    name = "prototype-rule-scorer"
    version = "1.0.0"

    def predict(self, alert: WazuhAlertRequest) -> PredictionResult:
        score = 10 + min(max(alert.rule_level, 0) * 5, 50)
        signals = _alert_signals(alert)
        explanations: list[str] = []
        attack_type = "unknown"

        if alert.rule_level >= 10:
            explanations.append(f"Wazuh rule level is high: {alert.rule_level}")
        if signals["sudo"]:
            score += 15
            attack_type = "privileged_command"
            explanations.append("Privileged sudo activity was detected")
        if signals["account_creation"]:
            score += 20
            attack_type = "account_creation"
            explanations.append("A new user account may have been created")
        if signals["ssh_failure"]:
            score += 15
            attack_type = "ssh_authentication_failure"
            explanations.append("SSH authentication failure was detected")
        if signals["brute_force"]:
            score += 30
            attack_type = "ssh_brute_force"
            explanations.append("Repeated or brute-force authentication activity was detected")
        if signals["fim"]:
            score += 20
            attack_type = "file_integrity_monitoring"
            explanations.append("File integrity monitoring activity was detected")
        if alert.source_ip:
            explanations.append(f"Source IP observed: {alert.source_ip}")

        score = min(score, 100)
        classification = _classification_for_score(score)
        confidence = {"benign": 0.65, "suspicious": 0.78, "malicious": 0.92}[classification]
        if not explanations:
            explanations.append("No high-risk indicators were identified by the current prototype")

        return PredictionResult(
            classification=classification,
            risk_score=score,
            confidence=confidence,
            attack_type=attack_type,
            explanation=explanations,
            recommended_action=_action_for_classification(classification),
        )


class JoblibPredictor:
    """Adapter for a scikit-learn compatible model stored with joblib."""

    name = "joblib-classifier"

    def __init__(self, model_path: Path, version: str = "1.0.0") -> None:
        try:
            import joblib
        except ImportError as exc:  # pragma: no cover - depends on optional deployment choice
            raise RuntimeError("joblib is required when PREDICTOR_BACKEND=joblib") from exc

        self._model: Any = joblib.load(model_path)
        self.version = version

    def predict(self, alert: WazuhAlertRequest) -> PredictionResult:
        signals = _alert_signals(alert)
        features = [[
            alert.rule_level,
            int(signals["sudo"]),
            int(signals["account_creation"]),
            int(signals["ssh_failure"]),
            int(signals["brute_force"]),
            int(signals["fim"]),
        ]]
        predicted = str(self._model.predict(features)[0]).lower()
        if predicted not in {"benign", "suspicious", "malicious"}:
            raise ValueError(f"Unsupported model class: {predicted}")
        classification = cast(Classification, predicted)

        confidence = 0.70
        if hasattr(self._model, "predict_proba"):
            confidence = float(max(self._model.predict_proba(features)[0]))
        score = {"benign": 25, "suspicious": 65, "malicious": 90}[classification]
        active = [name for name, enabled in signals.items() if enabled]

        return PredictionResult(
            classification=classification,
            risk_score=score,
            confidence=max(0.0, min(confidence, 1.0)),
            attack_type=active[0] if active else "unknown",
            explanation=[f"Model prediction using signals: {', '.join(active) or 'none'}"],
            recommended_action=_action_for_classification(classification),
        )



def build_predictor() -> Predictor:
    # Mặc định sử dụng pytorch model nếu không chỉ định
    backend = os.getenv("PREDICTOR_BACKEND", "pytorch").lower()
    
    if backend and backend not in ("pytorch", "joblib", "mock"):
        raise RuntimeError(f"Invalid PREDICTOR_BACKEND '{backend}'. Must be 'pytorch', 'joblib', or 'mock'.")

    if backend == "joblib":
        model_path = os.getenv("MODEL_PATH")
        if not model_path:
            raise RuntimeError("MODEL_PATH must be set when PREDICTOR_BACKEND=joblib")
        return JoblibPredictor(Path(model_path), os.getenv("MODEL_VERSION", "1.0.0"))

    if backend == "mock":
        return MockPredictor()

    if backend == "pytorch":
        from ai_service.pytorch_predictor import PyTorchSequencePredictor
        base_dir = Path(__file__).parent.parent
        models_dir = base_dir / "models"
        
        vocab_path = Path(os.getenv("VOCAB_PATH", str(models_dir / "vocab.json")))
        mitre_map_path = models_dir / "tier2_mitre_mapping.json"
        thresh_path = models_dir / "tier1_thresholds.json"
        reliable_path = models_dir / "tier2_reliable_classes.json"
        confidence_path = models_dir / "tier2_confidence_gate.json"
        
        return PyTorchSequencePredictor(
            models_dir=models_dir, 
            vocab_path=vocab_path, 
            mitre_map_path=mitre_map_path, 
            thresh_path=thresh_path,
            reliable_path=reliable_path,
            confidence_path=confidence_path,
            version=os.getenv("MODEL_VERSION", "2.0.0")
        )
        
    return MockPredictor()

