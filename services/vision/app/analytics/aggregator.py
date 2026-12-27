"""Analytics engine for Smart Attend Phase 2.

A snapshot is an aggregate taken at a point in time. Within one snapshot a
temporary track ID is counted once even if the CV layer supplied duplicates.
This module never infers attention, emotion, or learning quality.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable, Sequence

ACTIVITY_LABELS = ("sitting", "standing", "moving", "unknown")
SNAPSHOT_LABEL_KEYS = {
    "sitting": "sitting_count",
    "standing": "standing_count",
    "moving": "moving_count",
    "unknown": "unknown_count",
}


def utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _parse_iso(timestamp: str) -> datetime:
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00"))


class AnalyticsEngine:
    @staticmethod
    def unique_detections(detections: Iterable[Any]) -> list[Any]:
        latest_by_track: dict[Any, Any] = {}
        for detection in detections:
            latest_by_track[detection.track_id] = detection
        return list(latest_by_track.values())

    def summarize_detections(self, detections: Iterable[Any]) -> dict[str, int]:
        unique = self.unique_detections(detections)
        counts = {label: 0 for label in ACTIVITY_LABELS}
        for detection in unique:
            activity = detection.activity
            if activity not in counts:
                activity = "unknown"
            counts[activity] += 1
        return {
            "people_count": len(unique),
            "sitting": counts["sitting"],
            "standing": counts["standing"],
            "moving": counts["moving"],
            "unknown": counts["unknown"],
        }

    def build_snapshot(
        self, session_id: str, timestamp: str, detections: Iterable[Any]
    ) -> dict[str, Any]:
        counts = self.summarize_detections(detections)
        return {
            "session_id": session_id,
            "timestamp": timestamp,
            "people_count": counts["people_count"],
            "sitting_count": counts["sitting"],
            "standing_count": counts["standing"],
            "moving_count": counts["moving"],
            "unknown_count": counts["unknown"],
        }

    @staticmethod
    def summarize_snapshots(snapshots: Sequence[dict[str, Any]]) -> dict[str, Any]:
        snapshot_count = len(snapshots)
        total_people = sum(int(snapshot["people_count"]) for snapshot in snapshots)
        totals = {
            label: sum(int(snapshot[SNAPSHOT_LABEL_KEYS[label]]) for snapshot in snapshots)
            for label in ACTIVITY_LABELS
        }
        percentages = {
            label: round((totals[label] / total_people) * 100.0, 2) if total_people else 0.0
            for label in ACTIVITY_LABELS
        }
        average_people = round(total_people / snapshot_count, 2) if snapshot_count else 0.0
        return {
            "snapshot_count": snapshot_count,
            "total_person_observations": total_people,
            "average_people_count": average_people,
            "activity_totals": totals,
            "activity_percentages": percentages,
        }

    @staticmethod
    def build_time_series(snapshots: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        series = []
        for snapshot in snapshots:
            series.append(
                {
                    "timestamp": snapshot["timestamp"],
                    "people_count": int(snapshot["people_count"]),
                    "sitting": int(snapshot["sitting_count"]),
                    "standing": int(snapshot["standing_count"]),
                    "moving": int(snapshot["moving_count"]),
                    "unknown": int(snapshot["unknown_count"]),
                }
            )
        return series

    @staticmethod
    def duration_seconds(
        session: dict[str, Any], now: str | None = None
    ) -> float:
        start = _parse_iso(str(session["started_at"]))
        end_raw = session.get("ended_at") or now or utc_now_iso()
        end = _parse_iso(str(end_raw))
        return round(max((end - start).total_seconds(), 0.0), 3)

    def analyze(
        self,
        session: dict[str, Any],
        snapshots: Sequence[dict[str, Any]],
        now: str | None = None,
    ) -> dict[str, Any]:
        summary = self.summarize_snapshots(snapshots)
        summary["duration_seconds"] = self.duration_seconds(session, now)
        return {
            "session_id": session["id"],
            "session": session,
            "summary": summary,
            "time_series": self.build_time_series(snapshots),
        }
