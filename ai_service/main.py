import hashlib
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response, StreamingResponse
from dotenv import load_dotenv

load_dotenv()

from ai_service.history import event_statistics, recent_events, stream_events
from ai_service.network_predictor import NetworkFlowPredictor
from ai_service.predictor import Predictor, build_predictor
from ai_service.schemas import (
    AIAnalysisResponse,
    NetworkFlowRequest,
    NetworkFlowResponse,
    SuricataFlowRequest,
    WazuhAlertRequest,
)
from ai_service.suricata_features import build_suricata_features
from ai_service.vulnerability_history import (
    recent_vulnerabilities,
    stream_vulnerabilities,
    vulnerability_statistics,
)

logger = logging.getLogger("wazuh-ai-api")
predictor: Predictor = build_predictor()
network_predictor: NetworkFlowPredictor | None = None
network_model_path = os.getenv("NETWORK_MODEL_PATH")
if network_model_path and Path(network_model_path).exists():
    network_predictor = NetworkFlowPredictor(Path(network_model_path))

app = FastAPI(
    title="Wazuh AI Analysis Service",
    description="Prototype service for Wazuh alert enrichment.",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/v1/openapi.json",
)
api = APIRouter(prefix="/api/v1")
static_dir = Path(__file__).parent / "static"


def create_alert_id(alert: WazuhAlertRequest) -> str:
    identity = {
        "timestamp": alert.timestamp,
        "agent_id": alert.agent_id,
        "rule_id": alert.rule_id,
        "full_log": alert.full_log,
    }
    serialized = json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:20]


@api.get("", tags=["System"], summary="List public API routes")
@api.get("/", include_in_schema=False)
async def api_index() -> dict[str, Any]:
    return {
        "service": "wazuh-ai-analysis",
        "version": app.version,
        "documentation": "/api/docs",
        "endpoints": {
            "health": "/api/v1/health",
            "info": "/api/v1/info",
            "alert_analysis": "/api/v1/analyze/alert",
            "suricata_analysis": "/api/v1/analyze/suricata-flow",
            "network_flow_analysis": "/api/v1/analyze/network-flow",
            "recent_events": "/api/v1/events/recent",
            "event_statistics": "/api/v1/events/stats",
            "event_stream": "/api/v1/events/stream",
            "vulnerability_recent": "/api/v1/vulnerability/events/recent",
            "vulnerability_statistics": "/api/v1/vulnerability/events/stats",
            "vulnerability_stream": "/api/v1/vulnerability/events/stream",
        },
    }


@app.get("/health", include_in_schema=False)
@api.get("/health", tags=["System"], summary="Check service health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "wazuh-ai-analysis"}


@app.get("/info", include_in_schema=False)
@api.get("/info", tags=["System"], summary="Get service and model information")
async def service_info() -> dict[str, Any]:
    return {
        "name": "Wazuh AI Analysis Service",
        "version": app.version,
        "model": predictor.name,
        "model_version": predictor.version,
        "network_model": network_predictor.name if network_predictor else None,
        "network_model_version": network_predictor.version if network_predictor else None,
        "network_feature_profile": network_predictor.feature_profile if network_predictor else None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/analyze", response_model=AIAnalysisResponse, include_in_schema=False)
@api.post(
    "/analyze/alert",
    response_model=AIAnalysisResponse,
    tags=["Analysis"],
    summary="Analyze a normalized Wazuh alert",
)
async def analyze_alert(alert: WazuhAlertRequest) -> AIAnalysisResponse:
    try:
        prediction = predictor.predict(alert)
        return AIAnalysisResponse(
            alert_id=create_alert_id(alert),
            original_rule_id=alert.rule_id,
            agent_name=alert.agent_name,
            classification=prediction.classification,
            risk_score=prediction.risk_score,
            confidence=prediction.confidence,
            attack_type=prediction.attack_type,
            explanation=prediction.explanation,
            recommended_action=prediction.recommended_action,
            model_name=predictor.name,
            model_version=predictor.version,
        )
    except Exception as exc:
        logger.exception("Unable to analyze alert")
        raise HTTPException(status_code=500, detail="Unable to analyze alert") from exc


@app.post(
    "/analyze/network-flow", response_model=NetworkFlowResponse, include_in_schema=False
)
@api.post(
    "/analyze/network-flow",
    response_model=NetworkFlowResponse,
    tags=["Analysis"],
    summary="Analyze pre-built network-flow features",
)
async def analyze_network_flow(flow: NetworkFlowRequest) -> NetworkFlowResponse:
    if network_predictor is None:
        raise HTTPException(
            status_code=503,
            detail="Network model is not configured; set NETWORK_MODEL_PATH",
        )
    try:
        return network_predictor.predict(flow)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unable to analyze network flow")
        raise HTTPException(status_code=500, detail="Unable to analyze network flow") from exc


@app.post(
    "/analyze/suricata-flow", response_model=NetworkFlowResponse, include_in_schema=False
)
@api.post(
    "/analyze/suricata-flow",
    response_model=NetworkFlowResponse,
    tags=["Analysis"],
    summary="Analyze a raw Suricata EVE flow",
)
async def analyze_suricata_flow(flow: SuricataFlowRequest) -> NetworkFlowResponse:
    if network_predictor is None:
        raise HTTPException(status_code=503, detail="Network model is not configured")
    if network_predictor.feature_profile != "suricata":
        raise HTTPException(
            status_code=409,
            detail="Configured model was not trained with the Suricata feature profile",
        )
    request = NetworkFlowRequest(
        event_id=flow.event_id,
        source="suricata_eve",
        features=build_suricata_features(flow.event),
        raw_event=flow.event,
    )
    try:
        return network_predictor.predict(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _event_file(source: Literal["ai", "wazuh"]) -> Path:
    if source == "wazuh":
        return Path(
            os.getenv("WAZUH_ALERT_FILE", "/var/ossec/logs/alerts/alerts.json")
        )
    return Path(os.getenv("AI_RESULT_FILE", "/var/ossec/logs/ai/ai-results.json"))


@api.get("/events/recent", tags=["Events"], summary="Read recent alert events")
async def get_recent_events(
    source: Literal["ai", "wazuh"] = "ai",
    limit: int = Query(default=100, ge=1, le=500),
    agent: str | None = Query(default=None, max_length=200),
    rule_id: str | None = Query(default=None, max_length=100),
    source_ip: str | None = Query(default=None, max_length=100),
    classification: str | None = Query(default=None, max_length=30),
) -> dict[str, Any]:
    return recent_events(
        _event_file(source),
        source,
        limit=limit,
        agent=agent,
        rule_id=rule_id,
        source_ip=source_ip,
        classification=classification,
    )


@api.get("/events/stats", tags=["Events"], summary="Summarize alert history")
async def get_event_statistics(
    source: Literal["ai", "wazuh"] = "ai",
    hours: int = Query(default=24, ge=1, le=24 * 30),
    agent: str | None = Query(default=None, max_length=200),
    rule_id: str | None = Query(default=None, max_length=100),
    source_ip: str | None = Query(default=None, max_length=100),
    classification: str | None = Query(default=None, max_length=30),
) -> dict[str, Any]:
    return event_statistics(
        _event_file(source),
        source,
        hours=hours,
        agent=agent,
        rule_id=rule_id,
        source_ip=source_ip,
        classification=classification,
    )


@api.get("/events/stream", tags=["Events"], summary="Stream new alerts with SSE")
async def get_event_stream(
    request: Request,
    source: Literal["ai", "wazuh"] = "ai",
) -> StreamingResponse:
    return StreamingResponse(
        stream_events(request, _event_file(source), source),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _vulnerability_file() -> Path:
    return Path(
        os.getenv(
            "VULNERABILITY_ENRICHED_FILE",
            "/var/ossec/logs/ai/enriched-vulnerabilities.jsonl",
        )
    )


@api.get(
    "/vulnerability/events/recent",
    tags=["Vulnerability"],
    summary="Read recent enriched vulnerability findings",
)
async def get_recent_vulnerabilities(
    limit: int = Query(default=100, ge=1, le=500),
    agent: str | None = Query(default=None, max_length=200),
    cve_id: str | None = Query(default=None, max_length=30),
    priority: str | None = Query(default=None, max_length=5),
    severity: str | None = Query(default=None, max_length=20),
) -> dict[str, Any]:
    return recent_vulnerabilities(
        _vulnerability_file(),
        limit=limit,
        agent=agent,
        cve_id=cve_id,
        priority=priority,
        severity=severity,
    )


@api.get(
    "/vulnerability/events/stats",
    tags=["Vulnerability"],
    summary="Summarize vulnerability findings",
)
async def get_vulnerability_statistics(
    hours: int = Query(default=24, ge=1, le=24 * 30),
    agent: str | None = Query(default=None, max_length=200),
    cve_id: str | None = Query(default=None, max_length=30),
    priority: str | None = Query(default=None, max_length=5),
    severity: str | None = Query(default=None, max_length=20),
) -> dict[str, Any]:
    return vulnerability_statistics(
        _vulnerability_file(),
        hours=hours,
        agent=agent,
        cve_id=cve_id,
        priority=priority,
        severity=severity,
    )


@api.get(
    "/vulnerability/events/stream",
    tags=["Vulnerability"],
    summary="Stream new vulnerability findings with SSE",
)
async def get_vulnerability_stream(
    request: Request,
) -> StreamingResponse:
    return StreamingResponse(
        stream_vulnerabilities(request, _vulnerability_file()),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/", include_in_schema=False)
async def dashboard() -> HTMLResponse:
    return HTMLResponse((static_dir / "index.html").read_text(encoding="utf-8"))


@app.get("/alerts", include_in_schema=False)
async def alerts_dashboard() -> HTMLResponse:
    return HTMLResponse((static_dir / "alerts.html").read_text(encoding="utf-8"))


@app.get("/vulnerability", include_in_schema=False)
async def vulnerability_dashboard() -> HTMLResponse:
    return HTMLResponse((static_dir / "vulnerability.html").read_text(encoding="utf-8"))


@app.get("/assets/styles.css", include_in_schema=False)
async def dashboard_styles() -> Response:
    return Response(
        (static_dir / "styles.css").read_text(encoding="utf-8"),
        media_type="text/css",
    )


@app.get("/assets/app.js", include_in_schema=False)
async def dashboard_script() -> Response:
    return Response(
        (static_dir / "app.js").read_text(encoding="utf-8"),
        media_type="application/javascript",
    )


@app.get("/assets/alerts.js", include_in_schema=False)
async def alerts_script() -> Response:
    return Response(
        (static_dir / "alerts.js").read_text(encoding="utf-8"),
        media_type="application/javascript",
    )


@app.get("/assets/vulnerability.js", include_in_schema=False)
async def vulnerability_script() -> Response:
    return Response(
        (static_dir / "vulnerability.js").read_text(encoding="utf-8"),
        media_type="application/javascript",
    )


@app.get("/favicon.svg", include_in_schema=False)
async def favicon() -> Response:
    return Response(
        (static_dir / "favicon.svg").read_text(encoding="utf-8"),
        media_type="image/svg+xml",
    )


@app.get("/docs", include_in_schema=False)
async def legacy_docs_redirect() -> RedirectResponse:
    return RedirectResponse(url="/api/docs")


app.include_router(api)
