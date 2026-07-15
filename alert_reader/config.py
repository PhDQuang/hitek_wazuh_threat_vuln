import logging
import os
from dataclasses import dataclass
from pathlib import Path


def _positive_float(name: str, default: str) -> float:
    value = float(os.getenv(name, default))
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


def _positive_int(name: str, default: str) -> int:
    value = int(os.getenv(name, default))
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    alert_file: Path
    ai_result_file: Path
    spool_db: Path
    ai_api_url: str
    min_rule_level: int
    request_timeout: float
    retry_base_seconds: float
    retry_max_seconds: float
    spool_batch_size: int
    dedup_retention_days: int
    poll_interval: float
    log_level: int

    @classmethod
    def from_env(cls) -> "Settings":
        min_rule_level = int(os.getenv("MIN_RULE_LEVEL", "3"))
        if not 0 <= min_rule_level <= 16:
            raise ValueError("MIN_RULE_LEVEL must be between 0 and 16")

        retry_base = _positive_float("RETRY_BASE_SECONDS", "1")
        retry_max = _positive_float("RETRY_MAX_SECONDS", "60")
        if retry_max < retry_base:
            raise ValueError("RETRY_MAX_SECONDS must be >= RETRY_BASE_SECONDS")

        level_name = os.getenv("LOG_LEVEL", "INFO").upper()
        log_level = getattr(logging, level_name, None)
        if not isinstance(log_level, int):
            raise ValueError(f"Unsupported LOG_LEVEL: {level_name}")

        return cls(
            alert_file=Path(os.getenv("WAZUH_ALERT_FILE", "/var/ossec/logs/alerts/alerts.json")),
            ai_result_file=Path(os.getenv("AI_RESULT_FILE", "/var/ossec/logs/ai/ai-results.json")),
            spool_db=Path(os.getenv("SPOOL_DB", "/var/ossec/logs/ai/ai-spool.db")),
            ai_api_url=os.getenv(
                "AI_API_URL", "http://127.0.0.1:8000/api/v1/analyze/alert"
            ),
            min_rule_level=min_rule_level,
            request_timeout=_positive_float("REQUEST_TIMEOUT", "10"),
            retry_base_seconds=retry_base,
            retry_max_seconds=retry_max,
            spool_batch_size=_positive_int("SPOOL_BATCH_SIZE", "50"),
            dedup_retention_days=_positive_int("DEDUP_RETENTION_DAYS", "7"),
            poll_interval=_positive_float("POLL_INTERVAL", "0.5"),
            log_level=log_level,
        )
