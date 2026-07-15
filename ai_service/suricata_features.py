from __future__ import annotations

from datetime import datetime
from typing import Any


def _nested(data: dict[str, Any], path: str, default: Any = None) -> Any:
    current: Any = data
    for key in path.split("."):
        if not isinstance(current, dict):
            return default
        current = current.get(key)
        if current is None:
            return default
    return current


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _duration_microseconds(event: dict[str, Any], flow: dict[str, Any]) -> float:
    age = _number(flow.get("age"), default=-1)
    if age >= 0:
        return age * 1_000_000
    start = flow.get("start")
    end = flow.get("end") or event.get("timestamp")
    if isinstance(start, str) and isinstance(end, str):
        try:
            start_time = datetime.fromisoformat(start.replace("Z", "+00:00"))
            end_time = datetime.fromisoformat(end.replace("Z", "+00:00"))
            return max((end_time - start_time).total_seconds() * 1_000_000, 0.0)
        except ValueError:
            pass
    return 0.0


def build_suricata_features(raw_event: dict[str, Any]) -> dict[str, float]:
    """Map a Suricata EVE flow or Wazuh-wrapped EVE record to CICIDS-compatible fields."""

    event = raw_event.get("data") if isinstance(raw_event.get("data"), dict) else raw_event
    flow = event.get("flow") if isinstance(event.get("flow"), dict) else {}
    forward_packets = _number(flow.get("pkts_toserver"))
    backward_packets = _number(flow.get("pkts_toclient"))
    forward_bytes = _number(flow.get("bytes_toserver"))
    backward_bytes = _number(flow.get("bytes_toclient"))
    duration = _duration_microseconds(event, flow)
    total_packets = forward_packets + backward_packets
    total_bytes = forward_bytes + backward_bytes
    duration_seconds = duration / 1_000_000

    return {
        "Destination Port": _number(event.get("dest_port") or flow.get("dest_port")),
        "Flow Duration": duration,
        "Total Fwd Packets": forward_packets,
        "Total Backward Packets": backward_packets,
        "Total Length of Fwd Packets": forward_bytes,
        "Total Length of Bwd Packets": backward_bytes,
        "Flow Bytes/s": total_bytes / duration_seconds if duration_seconds > 0 else 0.0,
        "Flow Packets/s": total_packets / duration_seconds if duration_seconds > 0 else 0.0,
        "Down/Up Ratio": backward_packets / forward_packets if forward_packets > 0 else 0.0,
        "Average Packet Size": total_bytes / total_packets if total_packets > 0 else 0.0,
        "Avg Fwd Segment Size": forward_bytes / forward_packets if forward_packets > 0 else 0.0,
        "Avg Bwd Segment Size": backward_bytes / backward_packets if backward_packets > 0 else 0.0,
    }
