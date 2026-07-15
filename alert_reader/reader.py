import hashlib
import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Protocol, TextIO

import requests

from alert_reader.config import Settings
from alert_reader.spool import AlertSpool, SpoolItem

logger = logging.getLogger("wazuh-alert-reader")


class HttpResponse(Protocol):
    def raise_for_status(self) -> None: ...

    def json(self) -> Any: ...


class HttpSession(Protocol):
    def post(self, url: str, *, json: dict[str, Any], timeout: float) -> HttpResponse: ...


def nested_get(data: dict[str, Any], path: str, default: Any = None) -> Any:
    current: Any = data
    for key in path.split("."):
        if not isinstance(current, dict):
            return default
        current = current.get(key)
        if current is None:
            return default
    return current


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def normalize_alert(alert: dict[str, Any]) -> dict[str, Any]:
    groups = nested_get(alert, "rule.groups", [])
    rule_groups = [str(group) for group in groups] if isinstance(groups, list) else []
    return {
        "timestamp": alert.get("timestamp"),
        "agent_id": nested_get(alert, "agent.id"),
        "agent_name": nested_get(alert, "agent.name"),
        "agent_ip": nested_get(alert, "agent.ip"),
        "rule_id": str(nested_get(alert, "rule.id", "")),
        "rule_level": _safe_int(nested_get(alert, "rule.level", 0)),
        "rule_description": nested_get(alert, "rule.description"),
        "rule_groups": rule_groups,
        "source_ip": nested_get(alert, "data.srcip") or nested_get(alert, "data.src_ip"),
        "source_user": nested_get(alert, "data.srcuser") or nested_get(alert, "data.src_user"),
        "full_log": alert.get("full_log"),
        "raw_alert": alert,
    }


def should_analyze(alert: dict[str, Any], min_rule_level: int) -> bool:
    groups = nested_get(alert, "rule.groups", [])
    if isinstance(groups, list) and any(str(group).lower() == "wazuh_ai" for group in groups):
        return False

    rule_id = _safe_int(nested_get(alert, "rule.id"), default=-1)
    if 100500 <= rule_id <= 100599:
        return False
    return _safe_int(nested_get(alert, "rule.level", 0)) >= min_rule_level


def alert_hash(normalized_alert: dict[str, Any]) -> str:
    identity = {
        "timestamp": normalized_alert.get("timestamp"),
        "agent_id": normalized_alert.get("agent_id"),
        "rule_id": normalized_alert.get("rule_id"),
        "full_log": normalized_alert.get("full_log"),
    }
    serialized = json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def send_to_ai(
    normalized_alert: dict[str, Any], settings: Settings, session: HttpSession
) -> dict[str, Any]:
    response = session.post(
        settings.ai_api_url,
        json=normalized_alert,
        timeout=settings.request_timeout,
    )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict):
        raise ValueError("AI service returned a non-object JSON response")
    return result


def write_ai_result(
    original_alert: dict[str, Any], ai_result: dict[str, Any], output_path: Path
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output = {
        "integration": "wazuh_ai",
        "event_type": "ai_alert_analysis",
        "timestamp": original_alert.get("timestamp"),
        "agent": {
            "id": nested_get(original_alert, "agent.id"),
            "name": nested_get(original_alert, "agent.name"),
            "ip": nested_get(original_alert, "agent.ip"),
        },
        "original_alert": {
            "rule_id": str(nested_get(original_alert, "rule.id", "")),
            "rule_level": _safe_int(nested_get(original_alert, "rule.level", 0)),
            "rule_description": nested_get(original_alert, "rule.description"),
            "rule_groups": nested_get(original_alert, "rule.groups", []),
            "source_ip": nested_get(original_alert, "data.srcip")
            or nested_get(original_alert, "data.src_ip"),
            "source_user": nested_get(original_alert, "data.srcuser")
            or nested_get(original_alert, "data.src_user"),
            "full_log": original_alert.get("full_log"),
        },
        "ai": ai_result,
    }
    with output_path.open("a", encoding="utf-8") as output_file:
        output_file.write(json.dumps(output, ensure_ascii=False, separators=(",", ":")) + "\n")
        output_file.flush()
        os.fsync(output_file.fileno())


def process_line(line: str, spool: AlertSpool, settings: Settings) -> bool:
    try:
        decoded = json.loads(line)
    except json.JSONDecodeError:
        logger.warning("Ignored malformed JSON alert")
        return False
    if not isinstance(decoded, dict):
        logger.warning("Ignored JSON alert that is not an object")
        return False
    if not should_analyze(decoded, settings.min_rule_level):
        return False

    normalized = normalize_alert(decoded)
    payload = {"original_alert": decoded, "normalized_alert": normalized}
    inserted = spool.enqueue(alert_hash(normalized), payload)
    if not inserted:
        logger.debug("Ignored duplicate alert rule=%s", normalized["rule_id"])
    return inserted


def _retry(spool: AlertSpool, item: SpoolItem, exc: Exception, settings: Settings) -> None:
    delay = spool.schedule_retry(
        item, str(exc), settings.retry_base_seconds, settings.retry_max_seconds
    )
    logger.warning(
        "Analysis failed hash=%s attempt=%d retry_in=%.1fs error=%s",
        item.alert_hash[:12],
        item.attempts + 1,
        delay,
        exc,
    )


def drain_spool(spool: AlertSpool, settings: Settings, session: HttpSession) -> int:
    completed = 0
    for item in spool.due(settings.spool_batch_size):
        try:
            normalized = item.payload["normalized_alert"]
            original = item.payload["original_alert"]
            ai_result = send_to_ai(normalized, settings, session)
            write_ai_result(original, ai_result, settings.ai_result_file)
            spool.mark_completed(item.alert_hash)
            completed += 1
            logger.info(
                "Analyzed alert rule=%s agent=%s risk=%s classification=%s",
                normalized.get("rule_id"),
                normalized.get("agent_name"),
                ai_result.get("risk_score"),
                ai_result.get("classification"),
            )
        except (requests.RequestException, ValueError, KeyError, TypeError, OSError) as exc:
            _retry(spool, item, exc, settings)
    return completed


def _open_alert_file(path: Path, start_at_end: bool) -> TextIO:
    alert_file = path.open("r", encoding="utf-8", errors="replace")
    if start_at_end:
        alert_file.seek(0, os.SEEK_END)
    return alert_file


def _was_rotated(alert_file: TextIO, path: Path) -> bool:
    try:
        current = os.fstat(alert_file.fileno())
        active = path.stat()
    except FileNotFoundError:
        return False
    return (current.st_dev, current.st_ino) != (active.st_dev, active.st_ino)


def follow_file(settings: Settings) -> None:
    logger.info("Reading Wazuh alerts from %s", settings.alert_file)
    alert_file: TextIO | None = None
    initial_open = True

    with AlertSpool(settings.spool_db) as spool, requests.Session() as session:
        removed = spool.prune_processed(settings.dedup_retention_days)
        if removed:
            logger.info("Pruned %d expired deduplication records", removed)
        try:
            while True:
                if alert_file is None:
                    if not settings.alert_file.exists():
                        drain_spool(spool, settings, session)
                        time.sleep(settings.poll_interval)
                        continue
                    alert_file = _open_alert_file(settings.alert_file, start_at_end=initial_open)
                    initial_open = False
                    logger.info("Opened alert file inode=%s", os.fstat(alert_file.fileno()).st_ino)

                position = alert_file.tell()
                line = alert_file.readline()
                if line:
                    if not line.endswith("\n"):
                        alert_file.seek(position)
                        time.sleep(settings.poll_interval)
                    else:
                        process_line(line, spool, settings)
                        drain_spool(spool, settings, session)
                    continue

                drain_spool(spool, settings, session)
                if _was_rotated(alert_file, settings.alert_file):
                    logger.info("Alert file rotation detected; reconnecting")
                    alert_file.close()
                    alert_file = None
                    continue
                try:
                    if settings.alert_file.stat().st_size < alert_file.tell():
                        logger.info("Alert file truncation detected; reading from beginning")
                        alert_file.seek(0)
                except FileNotFoundError:
                    pass
                time.sleep(settings.poll_interval)
        finally:
            if alert_file is not None:
                alert_file.close()


def main() -> None:
    settings = Settings.from_env()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    try:
        follow_file(settings)
    except KeyboardInterrupt:
        logger.info("Alert reader stopped")


if __name__ == "__main__":
    main()
