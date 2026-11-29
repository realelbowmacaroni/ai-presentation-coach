"""SQLite section 4.3 event store (stdlib ``sqlite3``).

Holds runs (with ``pipeline_version`` and ``config_hash``) and their events as
JSON. Hidden ``shadow_ratings`` are stored in their own table and are returned
only by ``internal_shadow_ratings``; every normal read method omits them.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Self

from coach.schemas import Event, SessionRecord, ShadowRating

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
  run_id TEXT PRIMARY KEY, pipeline_version TEXT NOT NULL, config_hash TEXT NOT NULL,
  talk_type TEXT NOT NULL, context TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(
  run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
  event_id TEXT NOT NULL, seq INTEGER NOT NULL, metric TEXT NOT NULL, json TEXT NOT NULL,
  PRIMARY KEY(run_id, event_id));
CREATE INDEX IF NOT EXISTS events_by_run ON events(run_id, seq);
CREATE TABLE IF NOT EXISTS shadow_ratings(
  run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
  event_id TEXT, json TEXT NOT NULL);
"""


def user_data_dir() -> Path:
    """Per-user app data folder (never inside the repo)."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "ai-presentation-coach"


def default_db_path() -> Path:
    return user_data_dir() / "coach.db"


class EventStore:
    def __init__(self, db_path: str | Path | None = None):
        self.path = Path(db_path) if db_path is not None else default_db_path()
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), timeout=30, check_same_thread=False)
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------- writes

    def create_run(
        self, run_id: str, pipeline_version: str, config_hash: str, talk_type: str, context: str
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO runs(run_id,pipeline_version,config_hash,talk_type,context,created_at)"
                " VALUES(?,?,?,?,?,?)",
                (run_id, pipeline_version, config_hash, talk_type, context,
                 datetime.now(UTC).isoformat(timespec="seconds")),
            )

    def insert_events(self, run_id: str, events: Iterable[Event]) -> int:
        """Insert events; per-event shadow ratings go to the hidden table."""
        n = 0
        with self._lock, self._conn:
            (seq,) = self._conn.execute(
                "SELECT COALESCE(MAX(seq)+1,0) FROM events WHERE run_id=?", (run_id,)
            ).fetchone()
            for e in events:
                plain = e.model_copy(update={"shadow_ratings": []})
                self._conn.execute(
                    "INSERT INTO events(run_id,event_id,seq,metric,json) VALUES(?,?,?,?,?)",
                    (run_id, e.id, seq + n, e.metric, plain.model_dump_json()),
                )
                for s in e.shadow_ratings:
                    self._conn.execute(
                        "INSERT INTO shadow_ratings(run_id,event_id,json) VALUES(?,?,?)",
                        (run_id, e.id, s.model_dump_json()),
                    )
                n += 1
        return n

    def insert_shadow_ratings(self, run_id: str, ratings: Iterable[ShadowRating]) -> None:
        with self._lock, self._conn:
            for s in ratings:
                self._conn.execute(
                    "INSERT INTO shadow_ratings(run_id,event_id,json) VALUES(?,NULL,?)",
                    (run_id, s.model_dump_json()),
                )

    def save_session(self, record: SessionRecord) -> None:
        """Store a whole SessionRecord (run header, events, hidden ratings)."""
        self.create_run(
            record.session_id, record.pipeline_version, record.config_hash,
            record.talk_type, record.context,
        )
        self.insert_events(record.session_id, record.events)
        self.insert_shadow_ratings(record.session_id, record.shadow_ratings)

    def delete_run(self, run_id: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM runs WHERE run_id=?", (run_id,))

    # -------------------------------------------------------------- reads

    def list_runs(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute("SELECT run_id FROM runs ORDER BY created_at, rowid").fetchall()
        return [r[0] for r in rows]

    def list_events(self, run_id: str, metric: str | None = None) -> list[Event]:
        sql = "SELECT json FROM events WHERE run_id=?"
        args: tuple = (run_id,)
        if metric is not None:
            sql += " AND metric=?"
            args += (metric,)
        with self._lock:
            rows = self._conn.execute(sql + " ORDER BY seq", args).fetchall()
        return [Event.model_validate_json(r[0]) for r in rows]

    def get_run(self, run_id: str) -> SessionRecord | None:
        """The run with its events; shadow ratings are never included."""
        with self._lock:
            row = self._conn.execute(
                "SELECT pipeline_version,config_hash,talk_type,context FROM runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
        if row is None:
            return None
        return SessionRecord(
            session_id=run_id, pipeline_version=row[0], config_hash=row[1],
            talk_type=row[2], context=row[3], events=self.list_events(run_id),
        )

    def internal_shadow_ratings(self, run_id: str) -> list[ShadowRating]:
        """Explicit internal accessor for offline audits. Never feed the UI."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT json FROM shadow_ratings WHERE run_id=? ORDER BY rowid", (run_id,)
            ).fetchall()
        return [ShadowRating.model_validate_json(r[0]) for r in rows]
