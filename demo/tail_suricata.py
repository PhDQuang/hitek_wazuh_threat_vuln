from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any, TextIO

import requests

from demo.replay_cicids import wazuh_result


def open_eve(path: Path, from_start: bool) -> TextIO:
    stream = path.open("r", encoding="utf-8", errors="replace")
    if not from_start:
        stream.seek(0, os.SEEK_END)
    return stream


def rotated(stream: TextIO, path: Path) -> bool:
    try:
        opened = os.fstat(stream.fileno())
        active = path.stat()
    except FileNotFoundError:
        return False
    return (opened.st_dev, opened.st_ino) != (active.st_dev, active.st_ino)


def analyze_event(
    event: dict[str, Any], api_url: str, timeout: float, session: requests.Session
) -> dict[str, Any]:
    response = session.post(
        api_url,
        json={"event_id": str(event.get("flow_id", "")) or None, "event": event},
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze live Suricata EVE flow events and emit Wazuh AI JSON")
    parser.add_argument("--eve-file", type=Path, default=Path("/var/log/suricata/eve.json"))
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000/api/v1/analyze/suricata-flow",
    )
    parser.add_argument("--output", type=Path, default=Path("/var/ossec/logs/ai/ai-results.json"))
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--poll-interval", type=float, default=0.5)
    parser.add_argument("--from-start", action="store_true")
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    stream: TextIO | None = None
    first_open = True
    sequence = 0
    with requests.Session() as session, args.output.open("a", encoding="utf-8") as output:
        try:
            while True:
                if stream is None:
                    if not args.eve_file.exists():
                        time.sleep(args.poll_interval)
                        continue
                    start_from_beginning = args.from_start if first_open else True
                    stream = open_eve(args.eve_file, start_from_beginning)
                    first_open = False
                position = stream.tell()
                line = stream.readline()
                if not line:
                    if rotated(stream, args.eve_file):
                        stream.close()
                        stream = None
                        continue
                    time.sleep(args.poll_interval)
                    continue
                if not line.endswith("\n"):
                    stream.seek(position)
                    time.sleep(args.poll_interval)
                    continue
                try:
                    event = json.loads(line)
                    if not isinstance(event, dict) or event.get("event_type") != "flow":
                        continue
                    sequence += 1
                    prediction = analyze_event(event, args.api_url, args.timeout, session)
                    result = wazuh_result(prediction, "live_unlabeled", sequence)
                    result["original_alert"]["rule_description"] = "Live Suricata EVE flow"
                    output.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
                    output.flush()
                    print(
                        f"flow_id={event.get('flow_id')} prediction={prediction['classification']} "
                        f"confidence={prediction['confidence']:.4f}"
                    )
                except (json.JSONDecodeError, requests.RequestException, ValueError, KeyError) as exc:
                    print(f"Skipped Suricata event: {exc}")
        finally:
            if stream is not None:
                stream.close()


if __name__ == "__main__":
    main()
