import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from ai_service.history import event_statistics, recent_events, stream_events


def _ai_event(classification: str, rule_id: str, source_ip: str) -> dict[str, Any]:
    return {
        "integration": "wazuh_ai",
        "event_type": "ai_alert_analysis",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "agent": {"id": "001", "name": "TEST1", "ip": "10.0.0.2"},
        "original_alert": {
            "rule_id": rule_id,
            "rule_level": 7,
            "rule_description": "Test event",
            "source_ip": source_ip,
        },
        "ai": {
            "classification": classification,
            "risk_score": 75,
            "attack_type": "test",
        },
    }


def _write_jsonl(path: Path, events: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(event) + "\n" for event in events), encoding="utf-8"
    )


def test_recent_ai_events_are_reversed_and_filtered(tmp_path: Path) -> None:
    path = tmp_path / "ai-results.json"
    _write_jsonl(
        path,
        [
            _ai_event("benign", "550", "192.0.2.1"),
            _ai_event("malicious", "5712", "192.0.2.10"),
        ],
    )

    result = recent_events(path, "ai", limit=10, agent="test1")
    filtered = recent_events(
        path, "ai", limit=10, classification="malicious", source_ip=".10"
    )

    assert result["available"] is True
    assert [item["original_alert"]["rule_id"] for item in result["items"]] == [
        "5712",
        "550",
    ]
    assert len(filtered["items"]) == 1
    assert filtered["items"][0]["ai"]["classification"] == "malicious"


def test_raw_wazuh_alert_is_normalized(tmp_path: Path) -> None:
    path = tmp_path / "alerts.json"
    raw = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "agent": {"id": "001", "name": "TEST1", "ip": "10.0.0.2"},
        "rule": {"id": "550", "level": 7, "description": "File changed", "groups": ["syscheck"]},
        "data": {"srcip": "198.51.100.4"},
        "full_log": "changed",
    }
    _write_jsonl(path, [raw])

    result = recent_events(path, "wazuh", source_ip="198.51")
    event = result["items"][0]
    assert event["source"] == "wazuh"
    assert event["original_alert"]["rule_id"] == "550"
    assert event["original_alert"]["source_ip"] == "198.51.100.4"
    assert event["ai"] is None


def test_statistics_count_classes_and_timeline(tmp_path: Path) -> None:
    path = tmp_path / "ai-results.json"
    _write_jsonl(
        path,
        [
            _ai_event("benign", "1", "192.0.2.1"),
            _ai_event("suspicious", "2", "192.0.2.2"),
            _ai_event("malicious", "3", "192.0.2.3"),
        ],
    )
    result = event_statistics(path, "ai", hours=24)
    assert result["counts"] == {
        "total": 3,
        "benign": 1,
        "suspicious": 1,
        "malicious": 1,
        "unclassified": 0,
    }
    assert result["timeline"][0]["total"] == 3


def test_missing_history_file_returns_available_false(tmp_path: Path) -> None:
    result = recent_events(tmp_path / "missing.json", "ai")
    assert result["available"] is False
    assert result["items"] == []


class ConnectedRequest:
    async def is_disconnected(self) -> bool:
        return False


@pytest.mark.anyio
async def test_sse_stream_emits_new_line(tmp_path: Path) -> None:
    path = tmp_path / "ai-results.json"
    path.write_text("", encoding="utf-8")
    generator = stream_events(ConnectedRequest(), path, "ai")
    try:
        status = await anext(generator)
        assert "event: status" in status
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(_ai_event("malicious", "5712", "192.0.2.10")) + "\n")
        alert = await anext(generator)
        assert "event: alert" in alert
        assert '"classification":"malicious"' in alert
    finally:
        await generator.aclose()
