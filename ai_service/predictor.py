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


class GroqPredictor:
    """Predictor using Groq Cloud API with multi-key rotation and JSON Schema output."""

    name = "groq-llm-threat-intelligence"

    def __init__(self, api_keys: list[str], model: str = "llama-3.3-70b-versatile", version: str = "1.0.0") -> None:
        self.api_keys = [k.strip() for k in api_keys if k.strip()]
        if not self.api_keys:
            raise RuntimeError("At least one Groq API key must be provided")
        self.model = model
        self.version = version
        self._key_index = 0
        self._mock_fallback = MockPredictor()

    def _get_next_key(self) -> str:
        key = self.api_keys[self._key_index % len(self.api_keys)]
        self._key_index += 1
        return key

    def predict(self, alert: WazuhAlertRequest) -> PredictionResult:
        import json
        import requests

        system_prompt = (
            "You are a Senior SOC Analyst and Threat Intelligence Expert. "
            "Analyze the given security log/alert and determine if it represents malicious, suspicious, or benign activity. "
            "Respond ONLY with a valid JSON object matching this schema:\n"
            "{\n"
            '  "classification": "benign" | "suspicious" | "malicious",\n'
            '  "risk_score": <int 0 to 100>,\n'
            '  "confidence": <float 0.0 to 1.0>,\n'
            '  "attack_type": "<short attack identifier, e.g. ssh_brute_force, powershell_obfuscation, privileged_command>",\n'
            '  "explanation": ["<short key point 1>", "<short key point 2>"],\n'
            '  "recommended_action": "<action recommendation>"\n'
            "}"
        )

        user_content = (
            f"Rule Level: {alert.rule_level}\n"
            f"Rule Description: {alert.rule_description or 'N/A'}\n"
            f"Rule Groups: {', '.join(alert.rule_groups)}\n"
            f"Agent Name: {alert.agent_name or 'N/A'} (IP: {alert.agent_ip or 'N/A'})\n"
            f"Source IP: {alert.source_ip or 'N/A'}, Source User: {alert.source_user or 'N/A'}\n"
            f"Full Log: {alert.full_log or 'N/A'}"
        )

        for _ in range(len(self.api_keys)):
            current_key = self._get_next_key()
            headers = {
                "Authorization": f"Bearer {current_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": self.model,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_content},
                ],
                "temperature": 0.2,
            }

            try:
                resp = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=10,
                )
                if resp.status_code == 429:
                    continue

                if resp.status_code == 200:
                    data = resp.json()
                    content = data["choices"][0]["message"]["content"]
                    parsed = json.loads(content)

                    raw_class = str(parsed.get("classification", "suspicious")).lower()
                    if raw_class not in {"benign", "suspicious", "malicious"}:
                        raw_class = "suspicious"
                    classification = cast(Classification, raw_class)

                    risk_score = int(parsed.get("risk_score", 50))
                    risk_score = max(0, min(100, risk_score))

                    confidence = float(parsed.get("confidence", 0.8))
                    confidence = max(0.0, min(1.0, confidence))

                    attack_type = str(parsed.get("attack_type", "unknown"))
                    raw_expl = parsed.get("explanation", [])
                    if isinstance(raw_expl, str):
                        explanation = [raw_expl]
                    elif isinstance(raw_expl, list):
                        explanation = [str(x) for x in raw_expl]
                    else:
                        explanation = ["LLM threat analysis completed."]

                    recommended_action = str(parsed.get("recommended_action", _action_for_classification(classification)))

                    return PredictionResult(
                        classification=classification,
                        risk_score=risk_score,
                        confidence=confidence,
                        attack_type=attack_type,
                        explanation=explanation,
                        recommended_action=recommended_action,
                    )
            except Exception:
                continue

        return self._mock_fallback.predict(alert)


def build_predictor() -> Predictor:
    groq_keys_str = os.getenv("GROQ_API_KEYS") or os.getenv("GROQ_API_KEY") or ""
    keys = [k.strip() for k in groq_keys_str.split(",") if k.strip()]
    
    backend = os.getenv("PREDICTOR_BACKEND", "").lower()

    if backend == "joblib":
        model_path = os.getenv("MODEL_PATH")
        if not model_path:
            raise RuntimeError("MODEL_PATH must be set when PREDICTOR_BACKEND=joblib")
        return JoblibPredictor(Path(model_path), os.getenv("MODEL_VERSION", "1.0.0"))

    if keys:
        model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        return GroqPredictor(api_keys=keys, model=model)

    return MockPredictor()


