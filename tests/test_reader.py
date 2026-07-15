import json
from pathlib import Path
from typing import Any

import requests

from alert_reader.config import Settings
from alert_reader.reader import (
    _open_alert_file,
    _was_rotated,
    alert_hash,
    drain_spool,
    normalize_alert,
    process_line,
    should_analyze,
)
from alert_reader.spool import AlertSpool


class FakeResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return {
            "service": "wazuh_ai_threat_service",
            "risk_score": 85,
            "classification": "malicious",
        }


class FakeSession:
    def post(self, *_args: object, **_kwargs: object) -> FakeResponse:
        return FakeResponse()


class FailingSession:
    def post(self, *_args: object, **_kwargs: object) -> FakeResponse:
        raise requests.ConnectionError("offline")


def settings(tmp_path: Path) -> Settings:
    return Settings(
        alert_file=tmp_path / "alerts.json",
        ai_result_file=tmp_path / "ai-results.json",
        spool_db=tmp_path / "spool.db",
        ai_api_url="http://test/analyze",
        min_rule_level=3,
        request_timeout=1,
        retry_base_seconds=1,
        retry_max_seconds=60,
        spool_batch_size=10,
        dedup_retention_days=7,
        poll_interval=0.01,
        log_level=20,
    )


def sample_alert() -> dict[str, Any]:
    return {
        "timestamp": "2026-01-01T00:00:00Z",
        "agent": {"id": "001", "name": "ubuntu", "ip": "10.0.0.2"},
        "rule": {"id": "5712", "level": 12, "description": "SSH failure", "groups": ["sshd"]},
        "data": {"srcip": "192.0.2.10", "srcuser": "tester"},
        "full_log": "Failed password",
    }


def test_normalize_has_required_schema() -> None:
    normalized = normalize_alert(sample_alert())
    assert set(normalized) == {
        "timestamp", "agent_id", "agent_name", "agent_ip", "rule_id", "rule_level",
        "rule_description", "rule_groups", "source_ip", "source_user", "full_log", "raw_alert",
    }


def test_filter_level_group_and_custom_rule_range() -> None:
    assert should_analyze(sample_alert(), 3)
    alert = sample_alert()
    alert["rule"]["groups"] = ["wazuh_ai"]
    assert not should_analyze(alert, 3)
    alert["rule"] = {"id": "100503", "level": 12, "groups": []}
    assert not should_analyze(alert, 3)
    alert["rule"] = {"id": "1", "level": "invalid", "groups": []}
    assert not should_analyze(alert, 3)


def test_spool_deduplicates_and_marks_processed(tmp_path: Path) -> None:
    config = settings(tmp_path)
    normalized = normalize_alert(sample_alert())
    digest = alert_hash(normalized)
    payload = {"original_alert": sample_alert(), "normalized_alert": normalized}
    with AlertSpool(config.spool_db) as spool:
        assert spool.enqueue(digest, payload)
        assert not spool.enqueue(digest, payload)
        spool.mark_completed(digest)
        assert not spool.enqueue(digest, payload)


def test_malformed_json_is_ignored(tmp_path: Path) -> None:
    config = settings(tmp_path)
    with AlertSpool(config.spool_db) as spool:
        assert not process_line("{bad json\n", spool, config)
        assert not process_line("[]\n", spool, config)
        assert spool.pending_count() == 0


def test_failed_api_remains_spooled_for_retry(tmp_path: Path) -> None:
    config = settings(tmp_path)
    with AlertSpool(config.spool_db) as spool:
        assert process_line(json.dumps(sample_alert()), spool, config)
        assert drain_spool(spool, config, FailingSession()) == 0
        assert spool.pending_count() == 1
        item = spool.due(10)
        assert item == []  # exponential backoff scheduled it in the future


def test_success_writes_json_line_and_completes(tmp_path: Path) -> None:
    config = settings(tmp_path)
    with AlertSpool(config.spool_db) as spool:
        process_line(json.dumps(sample_alert()), spool, config)
        assert drain_spool(spool, config, FakeSession()) == 1
        assert spool.pending_count() == 0
        output = json.loads(config.ai_result_file.read_text(encoding="utf-8"))
        assert output["integration"] == "wazuh_ai"
        assert output["event_type"] == "ai_alert_analysis"
        assert output["ai"]["classification"] == "malicious"
        assert output["original_alert"]["source_ip"] == "192.0.2.10"


def test_initial_open_skips_history_and_rotation_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "alerts.json"
    path.write_text("old alert\n", encoding="utf-8")
    alert_file = _open_alert_file(path, start_at_end=True)
    try:
        assert alert_file.readline() == ""
        rotated = tmp_path / "alerts.json.1"
        path.rename(rotated)
        path.write_text("new alert\n", encoding="utf-8")
        assert _was_rotated(alert_file, path)
    finally:
        alert_file.close()
