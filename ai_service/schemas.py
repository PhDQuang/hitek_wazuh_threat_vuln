from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


Classification = Literal["benign", "suspicious", "malicious"]


class WazuhAlertRequest(BaseModel):
    """Normalized alert accepted by the analysis service."""

    model_config = ConfigDict(extra="forbid")

    timestamp: str | None = None
    agent_id: str | None = None
    agent_name: str | None = None
    agent_ip: str | None = None
    rule_id: str | None = None
    rule_level: int = Field(default=0, ge=0, le=16)
    rule_description: str | None = None
    rule_groups: list[str] = Field(default_factory=list)
    source_ip: str | None = None
    source_user: str | None = None
    full_log: str | None = None
    raw_alert: dict[str, Any] = Field(default_factory=dict)


class AIAnalysisResponse(BaseModel):
    """Stable response contract shared by every predictor implementation."""

    service: str = "wazuh_ai_threat_service"
    alert_id: str
    original_rule_id: str | None = None
    agent_name: str | None = None
    classification: Classification
    risk_score: int = Field(ge=0, le=100)
    confidence: float = Field(ge=0.0, le=1.0)
    attack_type: str
    explanation: list[str]
    recommended_action: str
    model_name: str
    model_version: str


class NetworkFlowRequest(BaseModel):
    """Numeric network-flow features using the schema stored with the model."""

    model_config = ConfigDict(extra="forbid")

    event_id: str | None = None
    source: str = "network_flow"
    features: dict[str, float | int | None]
    raw_event: dict[str, Any] = Field(default_factory=dict)


class NetworkFlowResponse(BaseModel):
    service: str = "wazuh_ai_network_threat_service"
    event_id: str
    classification: str
    is_attack: bool
    confidence: float = Field(ge=0.0, le=1.0)
    probabilities: dict[str, float]
    model_name: str
    model_version: str


class SuricataFlowRequest(BaseModel):
    """Raw Suricata EVE flow, optionally wrapped in a Wazuh alert data field."""

    model_config = ConfigDict(extra="forbid")

    event_id: str | None = None
    event: dict[str, Any]
