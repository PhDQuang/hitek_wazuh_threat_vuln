import json
from pathlib import Path
from typing import Iterator

import httpx
import pytest

from ai_service import main
from ai_service.predictor import MockPredictor, Predictor


@pytest.fixture(autouse=True)
def mock_predictor(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    predictor: Predictor = MockPredictor()
    monkeypatch.setattr(main, "predictor", predictor)
    yield


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def api_client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=main.app)
    return httpx.AsyncClient(transport=transport, base_url="http://testserver")


@pytest.mark.anyio
async def test_health_and_info() -> None:
    async with api_client() as client:
        assert (await client.get("/api/v1/health")).json()["status"] == "ok"
        info = await client.get("/api/v1/info")
        assert info.status_code == 200
        assert info.json()["model"] == "prototype-rule-scorer"


@pytest.mark.anyio
async def test_analyze_returns_contract() -> None:
    payload = {
        "timestamp": "2026-01-01T00:00:00Z",
        "agent_id": "001",
        "agent_name": "ubuntu",
        "rule_id": "5712",
        "rule_level": 12,
        "rule_description": "sshd: brute force authentication failures",
        "rule_groups": ["sshd", "authentication_failed"],
        "full_log": "Failed password for invalid user",
        "raw_alert": {},
    }
    async with api_client() as client:
        response = await client.post("/api/v1/analyze/alert", json=payload)
    body = response.json()
    assert response.status_code == 200
    assert body["service"] == "wazuh_ai_threat_service"
    assert body["classification"] == "malicious"
    assert 0 <= body["risk_score"] <= 100
    assert body["original_rule_id"] == "5712"


@pytest.mark.anyio
async def test_fim_signal_is_scored() -> None:
    async with api_client() as client:
        response = await client.post(
            "/api/v1/analyze/alert",
            json={
                "rule_id": "550",
                "rule_level": 5,
                "rule_description": "Integrity checksum changed for a file",
                "rule_groups": ["syscheck"],
            },
        )
    assert response.status_code == 200
    assert response.json()["attack_type"] == "file_integrity_monitoring"


@pytest.mark.parametrize("level", [-1, 17, "not-a-number"])
@pytest.mark.anyio
async def test_invalid_rule_level_returns_422(level: object) -> None:
    async with api_client() as client:
        response = await client.post("/api/v1/analyze/alert", json={"rule_level": level})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_network_endpoint_requires_configured_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "network_predictor", None)
    async with api_client() as client:
        response = await client.post(
            "/api/v1/analyze/network-flow", json={"features": {"x": 1}}
        )
    assert response.status_code == 503


@pytest.mark.anyio
async def test_dashboard_and_api_navigation() -> None:
    async with api_client() as client:
        dashboard = await client.get("/")
        api_index = await client.get("/api/v1")
        stylesheet = await client.get("/assets/styles.css")
        alerts_page = await client.get("/alerts")
        alerts_script = await client.get("/assets/alerts.js")
        favicon = await client.get("/favicon.svg")
        docs_redirect = await client.get("/docs", follow_redirects=False)

    assert dashboard.status_code == 200
    assert "Wazuh AI" in dashboard.text
    assert api_index.json()["documentation"] == "/api/docs"
    assert stylesheet.status_code == 200
    assert alerts_page.status_code == 200
    assert "Alert Center" in alerts_page.text
    assert alerts_script.status_code == 200
    assert favicon.headers["content-type"].startswith("image/svg+xml")
    assert docs_redirect.status_code in {307, 308}
    assert docs_redirect.headers["location"] == "/api/docs"


@pytest.mark.anyio
async def test_legacy_routes_remain_compatible() -> None:
    async with api_client() as client:
        health = await client.get("/health")
        response = await client.post("/analyze", json={"rule_id": "1", "rule_level": 3})

    assert health.status_code == 200
    assert response.status_code == 200


@pytest.mark.anyio
async def test_event_history_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    timestamp = "2026-07-15T00:00:00Z"
    result_file = tmp_path / "ai-results.json"
    result_file.write_text(
        json.dumps(
            {
                "timestamp": timestamp,
                "agent": {"id": "001", "name": "TEST1"},
                "original_alert": {"rule_id": "550", "source_ip": "192.0.2.10"},
                "ai": {"classification": "suspicious", "risk_score": 60},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("AI_RESULT_FILE", str(result_file))

    async with api_client() as client:
        recent = await client.get(
            "/api/v1/events/recent",
            params={"agent": "TEST1", "rule_id": "550"},
        )
        stats = await client.get("/api/v1/events/stats", params={"hours": 720})

    assert recent.status_code == 200
    assert recent.json()["items"][0]["ai"]["classification"] == "suspicious"
    assert stats.status_code == 200


def test_groq_predictor_rotation_and_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    from ai_service.predictor import GroqPredictor, WazuhAlertRequest

    predictor = GroqPredictor(api_keys=["key1", "key2", "key3", "key4"])
    assert predictor.name == "groq-llm-threat-intelligence"
    assert predictor._get_next_key() == "key1"
    assert predictor._get_next_key() == "key2"

    alert = WazuhAlertRequest(
        rule_id="5712",
        rule_level=12,
        rule_description="sshd: brute force authentication failures",
        rule_groups=["sshd"],
        full_log="Failed password for invalid user root",
    )
    # Testing fallback behavior when mock requests fail
    result = predictor.predict(alert)
    assert result.classification in {"benign", "suspicious", "malicious"}
    assert 0 <= result.risk_score <= 100

