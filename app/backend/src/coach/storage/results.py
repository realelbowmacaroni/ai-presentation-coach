"""Persisted finished-job results, so reports survive an app restart.

One small table in the same SQLite file as the event store (the per-user data
folder). The raw result is stored exactly as the pipeline returned it; the UI
privacy firewall is applied on every read, as for in-memory sessions.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from coach.storage.store import default_db_path

SCHEMA = """
CREATE TABLE IF NOT EXISTS session_results(
  session_id TEXT PRIMARY KEY, result_json TEXT NOT NULL,
  keep_media INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
"""


class ResultStore:
    def __init__(self, db_path: str | Path | None = None):
        path = Path(db_path) if db_path is not None else default_db_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def save(self, session_id: str, result: dict[str, Any], keep_media: bool) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO session_results VALUES(?,?,?,?)",
                (
                    session_id,
                    json.dumps(result, default=str),
                    int(keep_media),
                    datetime.now(UTC).isoformat(),
                ),
            )

    def load(self, session_id: str) -> tuple[dict[str, Any], bool] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT result_json, keep_media FROM session_results WHERE session_id=?",
                (session_id,),
            ).fetchone()
        return (json.loads(row[0]), bool(row[1])) if row else None

    def delete(self, session_id: str) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM session_results WHERE session_id=?", (session_id,)
            )
        return cur.rowcount > 0

    def list_ids(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT session_id FROM session_results ORDER BY created_at DESC"
            ).fetchall()
        return [r[0] for r in rows]
