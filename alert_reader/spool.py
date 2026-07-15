import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class SpoolItem:
    alert_hash: str
    payload: dict[str, Any]
    attempts: int


class AlertSpool:
    """Persistent retry queue and processed-alert deduplication store."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(path, timeout=30)
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute("PRAGMA synchronous=FULL")
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS pending_alerts (
                alert_hash TEXT PRIMARY KEY,
                payload TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                next_attempt REAL NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                last_error TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_pending_due
                ON pending_alerts(next_attempt, created_at);
            CREATE TABLE IF NOT EXISTS processed_alerts (
                alert_hash TEXT PRIMARY KEY,
                processed_at REAL NOT NULL
            );
            """
        )
        self._connection.commit()

    def enqueue(self, alert_hash: str, payload: dict[str, Any]) -> bool:
        serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        cursor = self._connection.execute(
            """
            INSERT OR IGNORE INTO pending_alerts(alert_hash, payload, created_at)
            SELECT ?, ?, ?
            WHERE NOT EXISTS (
                SELECT 1 FROM processed_alerts WHERE alert_hash = ?
            )
            """,
            (alert_hash, serialized, time.time(), alert_hash),
        )
        self._connection.commit()
        return cursor.rowcount == 1

    def due(self, limit: int) -> list[SpoolItem]:
        rows = self._connection.execute(
            """
            SELECT alert_hash, payload, attempts
            FROM pending_alerts
            WHERE next_attempt <= ?
            ORDER BY created_at
            LIMIT ?
            """,
            (time.time(), limit),
        ).fetchall()
        return [
            SpoolItem(alert_hash=row[0], payload=json.loads(row[1]), attempts=row[2])
            for row in rows
        ]

    def schedule_retry(
        self,
        item: SpoolItem,
        error: str,
        base_seconds: float,
        max_seconds: float,
    ) -> float:
        delay = min(base_seconds * (2**min(item.attempts, 30)), max_seconds)
        self._connection.execute(
            """
            UPDATE pending_alerts
            SET attempts = attempts + 1, next_attempt = ?, last_error = ?
            WHERE alert_hash = ?
            """,
            (time.time() + delay, error[:1000], item.alert_hash),
        )
        self._connection.commit()
        return delay

    def mark_completed(self, alert_hash: str) -> None:
        with self._connection:
            self._connection.execute(
                "INSERT OR IGNORE INTO processed_alerts(alert_hash, processed_at) VALUES (?, ?)",
                (alert_hash, time.time()),
            )
            self._connection.execute(
                "DELETE FROM pending_alerts WHERE alert_hash = ?", (alert_hash,)
            )

    def pending_count(self) -> int:
        row = self._connection.execute("SELECT COUNT(*) FROM pending_alerts").fetchone()
        return int(row[0]) if row else 0

    def prune_processed(self, retention_days: int) -> int:
        cutoff = time.time() - retention_days * 86400
        cursor = self._connection.execute(
            "DELETE FROM processed_alerts WHERE processed_at < ?", (cutoff,)
        )
        self._connection.commit()
        return cursor.rowcount

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "AlertSpool":
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()
