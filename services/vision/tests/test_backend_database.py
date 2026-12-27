import sqlite3

import pytest

from app.database.connection import Database
from app.database.repository import ActiveSessionConflict, SessionRepository

START = "2026-12-27T08:00:00.000Z"


def make_repository(tmp_path) -> tuple[Database, SessionRepository]:
    database = Database(tmp_path / "smart_attend.db")
    return database, SessionRepository(database)


def create_session(repository: SessionRepository, session_id: str, started_at: str = START):
    return repository.create_session(
        session_id=session_id,
        started_at=started_at,
        camera_source="0",
        created_at=started_at,
    )


def snapshot(session_id: str, timestamp: str = START, people: int = 2):
    return {
        "session_id": session_id,
        "timestamp": timestamp,
        "people_count": people,
        "sitting_count": people,
        "standing_count": 0,
        "moving_count": 0,
        "unknown_count": 0,
    }


def test_database_rejects_in_memory_path():
    with pytest.raises(ValueError):
        Database(":memory:")


def test_schema_has_tables_foreign_key_indexes_and_pragmas(tmp_path):
    database, _ = make_repository(tmp_path)
    connection = database.connect()
    try:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert {"monitoring_sessions", "activity_snapshots"}.issubset(tables)
        indexes = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index'"
            ).fetchall()
        }
        assert "idx_monitoring_sessions_single_active" in indexes
        assert "idx_activity_snapshots_session_time" in indexes
        foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(activity_snapshots)"
        ).fetchall()
        assert any(
            row["table"] == "monitoring_sessions"
            and row["from"] == "session_id"
            and row["on_delete"] == "CASCADE"
            for row in foreign_keys
        )
    finally:
        connection.close()


def test_only_one_active_session_is_allowed_in_database(tmp_path):
    database, repository = make_repository(tmp_path)
    first = create_session(repository, "session-1")
    assert first["status"] == "active"
    assert first["ended_at"] is None

    with pytest.raises(ActiveSessionConflict) as conflict:
        create_session(repository, "session-2")
    assert conflict.value.active_session_id == "session-1"

    with pytest.raises(sqlite3.IntegrityError):
        with database.connection() as connection:
            connection.execute(
                """
                INSERT INTO monitoring_sessions
                    (id, started_at, ended_at, status, camera_source, created_at)
                VALUES ('session-x', ?, NULL, 'active', '0', ?)
                """,
                (START, START),
            )

    repository.end_session("session-1", ended_at="2026-12-27T08:00:02.000Z")
    second = create_session(repository, "session-2", "2026-12-27T08:00:03.000Z")
    assert second["status"] == "active"


def test_snapshot_foreign_key_check_and_cascade(tmp_path):
    database, repository = make_repository(tmp_path)
    create_session(repository, "session-1")

    with pytest.raises(sqlite3.IntegrityError):
        repository.insert_snapshot(snapshot("missing-session"))

    with pytest.raises(sqlite3.IntegrityError):
        repository.insert_snapshot(
            {
                **snapshot("session-1"),
                "people_count": 3,
            }
        )

    with pytest.raises(sqlite3.IntegrityError):
        repository.insert_snapshot(
            {
                **snapshot("session-1"),
                "sitting_count": -1,
                "people_count": 1,
            }
        )

    inserted_id = repository.insert_snapshot(snapshot("session-1"))
    assert isinstance(inserted_id, int)
    assert len(repository.get_snapshots("session-1")) == 1

    with database.connection() as connection:
        connection.execute("DELETE FROM monitoring_sessions WHERE id = 'session-1'")
        count = connection.execute("SELECT COUNT(*) FROM activity_snapshots").fetchone()[0]
    assert count == 0


def test_session_history_ordering_and_stale_session_recovery(tmp_path):
    _, repository = make_repository(tmp_path)
    create_session(repository, "session-old", "2026-12-27T08:00:00.000Z")
    assert repository.recover_stale_sessions("2026-12-27T08:00:05.000Z") == 1
    recovered = repository.get_session("session-old")
    assert recovered["status"] == "stopped"
    assert recovered["ended_at"] == "2026-12-27T08:00:05.000Z"

    create_session(repository, "session-new", "2026-12-27T08:00:06.000Z")
    assert repository.recover_stale_sessions("2026-12-27T08:00:07.000Z") == 1

    sessions = repository.list_sessions()
    assert [session["id"] for session in sessions] == ["session-new", "session-old"]
    assert [session["id"] for session in repository.list_sessions(limit=1)] == [
        "session-new"
    ]
    assert [session["id"] for session in repository.list_sessions(limit=1, offset=1)] == [
        "session-old"
    ]


def test_snapshots_are_returned_in_timestamp_order(tmp_path):
    _, repository = make_repository(tmp_path)
    create_session(repository, "session-1")
    repository.insert_snapshot(snapshot("session-1", "2026-12-27T08:00:05.000Z", 3))
    repository.insert_snapshot(snapshot("session-1", "2026-12-27T08:00:00.000Z", 1))
    timestamps = [item["timestamp"] for item in repository.get_snapshots("session-1")]
    assert timestamps == [
        "2026-12-27T08:00:00.000Z",
        "2026-12-27T08:00:05.000Z",
    ]
