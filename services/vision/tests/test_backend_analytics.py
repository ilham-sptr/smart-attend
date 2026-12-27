from datetime import datetime

from app.analytics.aggregator import AnalyticsEngine
from app.services.websocket_hub import WebSocketHub


class Detection:
    def __init__(self, track_id, activity, confidence=0.9, bbox=(0, 0, 10, 10)):
        self.track_id = track_id
        self.activity = activity
        self.activity_confidence = confidence
        self.bbox = bbox


def test_duplicate_track_id_is_counted_once_per_snapshot():
    engine = AnalyticsEngine()
    detections = [
        Detection(1, "sitting", 0.9),
        Detection(3, "standing"),
        Detection(1, "standing", 0.8),
        Detection(3, "sitting", 0.7),
        Detection(5, "moving"),
    ]
    counts = engine.summarize_detections(detections)
    assert counts == {
        "people_count": 3,
        "sitting": 1,
        "standing": 1,
        "moving": 1,
        "unknown": 0,
    }
    unique = engine.unique_detections(detections)
    assert [detection.track_id for detection in unique] == [1, 3, 5]
    assert [detection.activity for detection in unique] == ["standing", "sitting", "moving"]


def test_unknown_or_unrecognized_activity_counts_as_unknown():
    engine = AnalyticsEngine()
    counts = engine.summarize_detections(
        [Detection(1, "unknown"), Detection(2, "daydreaming"), Detection(3, "sitting")]
    )
    assert counts == {
        "people_count": 3,
        "sitting": 1,
        "standing": 0,
        "moving": 0,
        "unknown": 2,
    }


def test_build_snapshot_matches_database_column_contract():
    engine = AnalyticsEngine()
    snapshot = engine.build_snapshot(
        "session-1",
        "2026-12-27T08:00:00.000Z",
        [Detection(1, "sitting"), Detection(2, "sitting"), Detection(2, "standing")],
    )
    assert snapshot == {
        "session_id": "session-1",
        "timestamp": "2026-12-27T08:00:00.000Z",
        "people_count": 2,
        "sitting_count": 1,
        "standing_count": 1,
        "moving_count": 0,
        "unknown_count": 0,
    }


def test_summarize_and_analyze_snapshots():
    engine = AnalyticsEngine()
    session = {
        "id": "session-1",
        "started_at": "2026-12-27T08:00:00.000Z",
        "ended_at": "2026-12-27T08:00:10.000Z",
        "status": "stopped",
        "camera_source": "0",
        "created_at": "2026-12-27T08:00:00.000Z",
    }
    snapshots = [
        {
            "timestamp": "2026-12-27T08:00:00.000Z",
            "people_count": 5,
            "sitting_count": 3,
            "standing_count": 1,
            "moving_count": 1,
            "unknown_count": 0,
        },
        {
            "timestamp": "2026-12-27T08:00:05.000Z",
            "people_count": 3,
            "sitting_count": 0,
            "standing_count": 2,
            "moving_count": 1,
            "unknown_count": 0,
        },
        {
            "timestamp": "2026-12-27T08:00:10.000Z",
            "people_count": 2,
            "sitting_count": 1,
            "standing_count": 0,
            "moving_count": 0,
            "unknown_count": 1,
        },
    ]
    result = engine.analyze(session, snapshots)
    assert result["session_id"] == "session-1"
    assert result["session"] == session
    summary = result["summary"]
    assert summary["snapshot_count"] == 3
    assert summary["total_person_observations"] == 10
    assert summary["average_people_count"] == 3.33
    assert summary["duration_seconds"] == 10.0
    assert summary["activity_totals"] == {
        "sitting": 4,
        "standing": 3,
        "moving": 2,
        "unknown": 1,
    }
    assert summary["activity_percentages"] == {
        "sitting": 40.0,
        "standing": 30.0,
        "moving": 20.0,
        "unknown": 10.0,
    }
    series = result["time_series"]
    assert len(series) == 3
    assert series[0] == {
        "timestamp": "2026-12-27T08:00:00.000Z",
        "people_count": 5,
        "sitting": 3,
        "standing": 1,
        "moving": 1,
        "unknown": 0,
    }
    datetime.fromisoformat(series[0]["timestamp"].replace("Z", "+00:00"))


def test_empty_session_analytics_returns_zeros_not_fabricated_values():
    engine = AnalyticsEngine()
    session = {
        "id": "empty",
        "started_at": "2026-12-27T08:00:00.000Z",
        "ended_at": "2026-12-27T08:00:01.000Z",
        "status": "stopped",
        "camera_source": "0",
        "created_at": "2026-12-27T08:00:00.000Z",
    }
    result = engine.analyze(session, [])
    assert result["time_series"] == []
    summary = result["summary"]
    assert summary["snapshot_count"] == 0
    assert summary["total_person_observations"] == 0
    assert summary["average_people_count"] == 0.0
    assert summary["activity_percentages"] == {
        "sitting": 0.0,
        "standing": 0.0,
        "moving": 0.0,
        "unknown": 0.0,
    }
    assert summary["duration_seconds"] == 1.0


def test_websocket_hub_is_latest_only_and_never_queues_every_frame():
    import asyncio

    async def scenario():
        hub = WebSocketHub()
        hub.bind_loop(asyncio.get_running_loop())
        queue = hub.subscribe()
        hub.publish_threadsafe({"frame": 1})
        hub.publish_threadsafe({"frame": 2})
        hub.publish_threadsafe({"frame": 3})
        await asyncio.sleep(0)
        assert queue.qsize() == 1
        assert queue.get_nowait() == {"frame": 3}
        assert hub.latest == {"frame": 3}
        hub.unsubscribe(queue)
        assert hub.subscriber_count == 0
        hub.clear_latest()
        assert hub.latest is None

    asyncio.run(scenario())
