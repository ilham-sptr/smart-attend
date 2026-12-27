"""Data access for monitoring sessions and periodic activity snapshots."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .connection import Database

SESSION_COLUMNS = ("id", "started_at", "ended_at", "status", "camera_source", "created_at")


class ActiveSessionConflict(Exception):
    """Raised when inserting a session would violate the single-active rule."""

    def __init__(self, active_session_id: str | None) -> None:
        super().__init__("A monitoring session is already active")
        self.active_session_id = active_session_id


def _session_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {column: row[column] for column in SESSION_COLUMNS}


def _snapshot_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "session_id": row["session_id"],
        "timestamp": row["timestamp"],
        "people_count": row["people_count"],
        "sitting_count": row["sitting_count"],
        "standing_count": row["standing_count"],
        "moving_count": row["moving_count"],
        "unknown_count": row["unknown_count"],
    }


class SessionRepository:
    def __init__(self, database: Database) -> None:
        self._database = database
        self._database.initialize()

    def ping(self) -> bool:
        with self._database.connection() as connection:
            row = connection.execute("SELECT 1 AS ok").fetchone()
        return bool(row and row["ok"] == 1)

    def create_session(
        self,
        *,
        session_id: str,
        started_at: str,
        camera_source: str,
        created_at: str,
    ) -> dict[str, Any]:
        try:
            with self._database.connection() as connection:
                connection.execute(
                    """
                    INSERT INTO monitoring_sessions
                        (id, started_at, ended_at, status, camera_source, created_at)
                    VALUES (?, ?, NULL, 'active', ?, ?)
                    """,
                    (session_id, started_at, camera_source, created_at),
                )
        except sqlite3.IntegrityError as exc:
            active = self.get_active_session()
            raise ActiveSessionConflict(active["id"] if active else None) from exc
        session = self.get_session(session_id)
        if session is None:
            raise RuntimeError("Session insert succeeded but row could not be read back")
        return session

    def get_active_session(self) -> dict[str, Any] | None:
        with self._database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM monitoring_sessions WHERE status = 'active' LIMIT 1"
            ).fetchone()
        return _session_dict(row)

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self._database.connection() as connection:
            row = connection.execute(
                "SELECT * FROM monitoring_sessions WHERE id = ?", (session_id,)
            ).fetchone()
        return _session_dict(row)

    def list_sessions(self, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM monitoring_sessions
                ORDER BY started_at DESC, created_at DESC, id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        return [_session_dict(row) for row in rows if row is not None]

    def end_session(
        self,
        session_id: str,
        *,
        ended_at: str,
        status: str = "stopped",
    ) -> dict[str, Any] | None:
        if status not in ("stopped", "error"):
            raise ValueError("Ended session status must be 'stopped' or 'error'")
        with self._database.connection() as connection:
            connection.execute(
                """
                UPDATE monitoring_sessions
                SET status = ?, ended_at = ?
                WHERE id = ? AND status = 'active'
                """,
                (status, ended_at, session_id),
            )
        return self.get_session(session_id)

    def recover_stale_sessions(self, ended_at: str) -> int:
        with self._database.connection() as connection:
            cursor = connection.execute(
                """
                UPDATE monitoring_sessions
                SET status = 'stopped', ended_at = ?
                WHERE status = 'active'
                """,
                (ended_at,),
            )
            return int(cursor.rowcount)

    def insert_snapshot(self, snapshot: dict[str, Any]) -> int:
        with self._database.connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO activity_snapshots (
                    session_id, timestamp, people_count,
                    sitting_count, standing_count, moving_count, unknown_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot["session_id"],
                    snapshot["timestamp"],
                    snapshot["people_count"],
                    snapshot["sitting_count"],
                    snapshot["standing_count"],
                    snapshot["moving_count"],
                    snapshot["unknown_count"],
                ),
            )
            snapshot_id = cursor.lastrowid
        if snapshot_id is None:
            raise RuntimeError("Snapshot insert did not return an id")
        return int(snapshot_id)

    def get_snapshots(self, session_id: str) -> list[dict[str, Any]]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """
                SELECT * FROM activity_snapshots
                WHERE session_id = ?
                ORDER BY timestamp ASC, id ASC
                """,
                (session_id,),
            ).fetchall()
        return [_snapshot_dict(row) for row in rows]

    def get_insight(self, session_id: str) -> dict[str, Any] | None:
        with self._database.connection() as connection:
            row = connection.execute(
                """
                SELECT session_id, created_at, model, content_json
                FROM session_insights
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        try:
            content = json.loads(row["content_json"])
        except (TypeError, json.JSONDecodeError):
            return None
        if not isinstance(content, dict):
            return None
        return {
            "session_id": row["session_id"],
            "created_at": row["created_at"],
            "model": row["model"],
            "content": content,
        }

    def upsert_insight(
        self,
        *,
        session_id: str,
        created_at: str,
        model: str,
        content: dict[str, Any],
    ) -> dict[str, Any]:
        serialized = json.dumps(content, ensure_ascii=True, separators=(",", ":"))
        with self._database.connection() as connection:
            connection.execute(
                """
                INSERT INTO session_insights (session_id, created_at, model, content_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    created_at = excluded.created_at,
                    model = excluded.model,
                    content_json = excluded.content_json
                """,
                (session_id, created_at, model, serialized),
            )
        insight = self.get_insight(session_id)
        if insight is None:
            raise RuntimeError("Insight upsert succeeded but row could not be read back")
        return insight
