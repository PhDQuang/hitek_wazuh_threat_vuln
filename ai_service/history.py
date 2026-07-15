"""Read JSON Lines alert files for the web history and realtime views."""

from __future__ import annotations

import asyncio
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Iterator, Literal


EventSource = Literal["ai", "wazuh"]


def _nested_get(data: dict[str, Any], path: str, default: Any = None) -> Any:
    current: Any = data
    for key in path.split("."):
        if not isinstance(current, dict):
            return default
        current = current.get(key)
        if current is None:
            return default
    return current


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def iter_lines_reverse(path: Path, chunk_size: int = 64 * 1024) -> Iterator[str]:
    """Yield non-empty UTF-8 lines from the end without loading the whole file."""

    with path.open("rb") as stream:
        stream.seek(0, os.SEEK_END)
        position = stream.tell()
        remainder = b""
        while position > 0:
            read_size = min(chunk_size, position)
            position -= read_size
            stream.seek(position)
            block = stream.read(read_size) + remainder
            parts = block.split(b"\n")
            remainder = parts[0]
            for part in reversed(parts[1:]):
                if part.strip():
                    yield part.decode("utf-8", errors="replace")
        if remainder.strip():
            yield remainder.decode("utf-8", errors="replace")


def normalize_event(decoded: dict[str, Any], source: EventSource) -> dict[str, Any]:
    if source == "ai":
        event = dict(decoded)
        event["source"] = "ai"
        original = event.get("original_alert")
        if not isinstance(original, dict):
            original = {}
            event["original_alert"] = original
        original.setdefault(
            "source_ip",
            _nested_get(decoded, "raw_alert.data.srcip")
            or _nested_get(decoded, "raw_alert.data.src_ip"),
        )
        return event

    groups = _nested_get(decoded, "rule.groups", [])
    if not isinstance(groups, list):
        groups = []
    return {
        "source": "wazuh",
        "timestamp": decoded.get("timestamp"),
        "agent": {
            "id": _nested_get(decoded, "agent.id"),
            "name": _nested_get(decoded, "agent.name"),
            "ip": _nested_get(decoded, "agent.ip"),
        },
        "original_alert": {
            "rule_id": str(_nested_get(decoded, "rule.id", "")),
            "rule_level": _nested_get(decoded, "rule.level", 0),
            "rule_description": _nested_get(decoded, "rule.description"),
            "rule_groups": [str(value) for value in groups],
            "source_ip": _nested_get(decoded, "data.srcip")
            or _nested_get(decoded, "data.src_ip"),
            "source_user": _nested_get(decoded, "data.srcuser")
            or _nested_get(decoded, "data.src_user"),
            "full_log": decoded.get("full_log"),
        },
        "ai": None,
        "raw_alert": decoded,
    }


def _contains(value: Any, expected: str | None) -> bool:
    if not expected:
        return True
    return expected.casefold() in str(value or "").casefold()


def matches_filters(
    event: dict[str, Any],
    *,
    agent: str | None = None,
    rule_id: str | None = None,
    source_ip: str | None = None,
    classification: str | None = None,
) -> bool:
    if agent and not any(
        _contains(_nested_get(event, path), agent)
        for path in ("agent.id", "agent.name", "agent.ip")
    ):
        return False
    if not _contains(_nested_get(event, "original_alert.rule_id"), rule_id):
        return False
    if not _contains(_nested_get(event, "original_alert.source_ip"), source_ip):
        return False
    if (
        classification
        and str(_nested_get(event, "ai.classification", "")).casefold()
        != classification.casefold()
    ):
        return False
    return True


def recent_events(
    path: Path,
    source: EventSource,
    *,
    limit: int = 100,
    scan_limit: int = 20_000,
    agent: str | None = None,
    rule_id: str | None = None,
    source_ip: str | None = None,
    classification: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "source": source,
        "path": str(path),
        "available": True,
        "detail": None,
        "scanned": 0,
        "items": [],
    }
    try:
        for line in iter_lines_reverse(path):
            result["scanned"] += 1
            if result["scanned"] > scan_limit:
                break
            try:
                decoded = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(decoded, dict):
                continue
            event = normalize_event(decoded, source)
            if matches_filters(
                event,
                agent=agent,
                rule_id=rule_id,
                source_ip=source_ip,
                classification=classification,
            ):
                result["items"].append(event)
                if len(result["items"]) >= limit:
                    break
    except FileNotFoundError:
        result.update(available=False, detail="File does not exist yet")
    except PermissionError:
        result.update(
            available=False,
            detail="API process does not have permission to read this file",
        )
    except OSError as exc:
        result.update(available=False, detail=f"Unable to read alert file: {exc}")
    return result


def event_statistics(
    path: Path,
    source: EventSource,
    *,
    hours: int = 24,
    scan_limit: int = 50_000,
    agent: str | None = None,
    rule_id: str | None = None,
    source_ip: str | None = None,
    classification: str | None = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=hours)
    counts: Counter[str] = Counter()
    buckets: dict[str, Counter[str]] = defaultdict(Counter)
    result: dict[str, Any] = {
        "source": source,
        "path": str(path),
        "available": True,
        "detail": None,
        "hours": hours,
        "counts": {},
        "timeline": [],
    }
    scanned = 0
    try:
        for line in iter_lines_reverse(path):
            scanned += 1
            if scanned > scan_limit:
                break
            try:
                decoded = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(decoded, dict):
                continue
            event = normalize_event(decoded, source)
            timestamp = _parse_timestamp(event.get("timestamp"))
            if timestamp is not None and timestamp < cutoff:
                continue
            if not matches_filters(
                event,
                agent=agent,
                rule_id=rule_id,
                source_ip=source_ip,
                classification=classification,
            ):
                continue
            label = str(_nested_get(event, "ai.classification", "unclassified"))
            if label not in {"benign", "suspicious", "malicious"}:
                label = "unclassified"
            counts["total"] += 1
            counts[label] += 1
            if timestamp is not None:
                bucket = (
                    timestamp.strftime("%Y-%m-%dT%H:00:00Z")
                    if hours <= 48
                    else timestamp.strftime("%Y-%m-%dT00:00:00Z")
                )
                buckets[bucket]["total"] += 1
                buckets[bucket][label] += 1
    except FileNotFoundError:
        result.update(available=False, detail="File does not exist yet")
    except PermissionError:
        result.update(
            available=False,
            detail="API process does not have permission to read this file",
        )
    except OSError as exc:
        result.update(available=False, detail=f"Unable to read alert file: {exc}")

    result["counts"] = {
        name: counts[name]
        for name in ("total", "benign", "suspicious", "malicious", "unclassified")
    }
    result["timeline"] = [
        {
            "bucket": bucket,
            **{
                name: values[name]
                for name in ("total", "benign", "suspicious", "malicious", "unclassified")
            },
        }
        for bucket, values in sorted(buckets.items())
    ]
    return result


def _sse(event: str, payload: dict[str, Any]) -> str:
    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {serialized}\n\n"


async def stream_events(request: Any, path: Path, source: EventSource) -> AsyncIterator[str]:
    """Tail a JSON Lines file and emit new objects as Server-Sent Events."""

    stream: Any = None
    active_identity: tuple[int, int] | None = None
    opened_once = False
    last_status: str | None = None
    try:
        while not await request.is_disconnected():
            if stream is None:
                try:
                    stream = path.open("r", encoding="utf-8", errors="replace")
                    if not opened_once:
                        stream.seek(0, os.SEEK_END)
                    opened_once = True
                    stat = os.fstat(stream.fileno())
                    active_identity = (stat.st_dev, stat.st_ino)
                    if last_status != "connected":
                        yield _sse("status", {"status": "connected", "source": source})
                        last_status = "connected"
                except FileNotFoundError:
                    if last_status != "missing":
                        yield _sse("status", {"status": "missing", "source": source})
                        last_status = "missing"
                    await asyncio.sleep(1)
                    continue
                except PermissionError:
                    if last_status != "permission_denied":
                        yield _sse(
                            "status", {"status": "permission_denied", "source": source}
                        )
                        last_status = "permission_denied"
                    await asyncio.sleep(2)
                    continue

            position = stream.tell()
            line = stream.readline()
            if line:
                if not line.endswith("\n"):
                    stream.seek(position)
                else:
                    try:
                        decoded = json.loads(line)
                    except json.JSONDecodeError:
                        decoded = None
                    if isinstance(decoded, dict):
                        yield _sse("alert", normalize_event(decoded, source))
                await asyncio.sleep(0)
                continue

            try:
                active = path.stat()
                identity = (active.st_dev, active.st_ino)
                if identity != active_identity or active.st_size < stream.tell():
                    stream.close()
                    stream = None
                    continue
            except FileNotFoundError:
                stream.close()
                stream = None
                continue
            await asyncio.sleep(0.75)
    finally:
        if stream is not None:
            stream.close()
