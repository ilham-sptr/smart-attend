"""SQLite connection helpers and schema for Smart Attend Phase 2."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS monitoring_sessions (
    id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('active', 'stopped', 'error')),
    camera_source TEXT NOT NULL,
    created_at TEXT NOT NULL,
    CHECK (
        (status = 'active' AND ended_at IS NULL)
        OR (status IN ('stopped', 'error') AND ended_at IS NOT NULL)
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_monitoring_sessions_single_active
    ON monitoring_sessions(status) WHERE status = 'active';

CREATE INDEX IF NOT EXISTS idx_monitoring_sessions_started_at
    ON monitoring_sessions(started_at DESC, created_at DESC);

CREATE TABLE IF NOT EXISTS activity_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES monitoring_sessions(id) ON DELETE CASCADE,
    timestamp TEXT NOT NULL,
    people_count INTEGER NOT NULL CHECK (people_count >= 0),
    sitting_count INTEGER NOT NULL CHECK (sitting_count >= 0),
    standing_count INTEGER NOT NULL CHECK (standing_count >= 0),
    moving_count INTEGER NOT NULL CHECK (moving_count >= 0),
    unknown_count INTEGER NOT NULL CHECK (unknown_count >= 0),
    CHECK (
        people_count = sitting_count + standing_count + moving_count + unknown_count
    )
);

CREATE INDEX IF NOT EXISTS idx_activity_snapshots_session_time
    ON activity_snapshots(session_id, timestamp, id);

CREATE TABLE IF NOT EXISTS session_insights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL UNIQUE REFERENCES monitoring_sessions(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    model TEXT NOT NULL,
    content_json TEXT NOT NULL
);
"""


class Database:
    """Owns the SQLite file location and creates short-lived connections."""

    def __init__(self, path: str | Path) -> None:
        if str(path) == ":memory:":
            raise ValueError("Use a file path for the SQLite database")
        self.path = Path(path)

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.path), timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
