"""Temporary cross-frame tracking, movement detection, and temporal smoothing.

Track IDs exist only to link detections between consecutive frames inside one
running session. They are not biometric identifiers and are never persisted.

Improvements over the first prototype:
- Constant-velocity prediction for matching and short-term occlusion recovery.
- Camera translation compensation (from optical flow) before measuring movement.
- Hysteresis on ``moving`` so a single noisy frame cannot flip the label.
- Time-windowed voting with a minimum number of observations, independent of FPS.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

from .activity_classifier import SITTING, STANDING, UNKNOWN
from .pose_estimator import Pose

MOVING = "moving"
Box = tuple[float, float, float, float]
Point = tuple[float, float]


@dataclass(frozen=True)
class Observation:
    bbox: Box
    detection_confidence: float
    pose: Pose
    posture: str
    posture_confidence: float


@dataclass(frozen=True)
class SmoothedDetection:
    track_id: int
    bbox: Box
    detection_confidence: float
    pose: Pose
    activity: str
    activity_confidence: float


@dataclass
class _Track:
    track_id: int
    bbox: Box
    first_seen: float
    last_seen: float
    velocity: Point = (0.0, 0.0)
    center_speed: float = 0.0
    moving_above_streak: int = 0
    moving_confirmed: bool = False
    history: deque[tuple[str, float, float]] = field(default_factory=deque)


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _iou(first: Box, second: Box) -> float:
    left = max(first[0], second[0])
    top = max(first[1], second[1])
    right = min(first[2], second[2])
    bottom = min(first[3], second[3])
    intersection = max(0.0, right - left) * max(0.0, bottom - top)
    if intersection <= 0.0:
        return 0.0
    first_area = max(0.0, first[2] - first[0]) * max(0.0, first[3] - first[1])
    second_area = max(0.0, second[2] - second[0]) * max(0.0, second[3] - second[1])
    union = first_area + second_area - intersection
    return intersection / union if union > 0.0 else 0.0


def _center(bbox: Box) -> Point:
    return (bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0


def _shifted(bbox: Box, shift: Point) -> Box:
    return (bbox[0] + shift[0], bbox[1] + shift[1], bbox[2] + shift[0], bbox[3] + shift[1])


class TemporalSmoother:
    def __init__(
        self,
        track_iou_threshold: float = 0.30,
        track_max_age_seconds: float = 1.20,
        moving_speed_threshold: float = 0.60,
        moving_exit_ratio: float = 0.50,
        moving_enter_observations: int = 2,
        speed_smoothing_alpha: float = 0.50,
        smoothing_window: int = 30,
        smoothing_window_seconds: float = 1.0,
        smoothing_min_observations: int = 2,
        smoothing_min_observation_seconds: float = 0.40,
    ) -> None:
        if not 0.0 <= track_iou_threshold <= 1.0:
            raise ValueError("track_iou_threshold must be between 0 and 1")
        if track_max_age_seconds < 0.0:
            raise ValueError("track_max_age_seconds must not be negative")
        if smoothing_window < 1:
            raise ValueError("smoothing_window must be at least 1")
        if smoothing_window_seconds <= 0.0:
            raise ValueError("smoothing_window_seconds must be positive")
        if smoothing_min_observations < 1:
            raise ValueError("smoothing_min_observations must be at least 1")
        if not 0.0 < speed_smoothing_alpha <= 1.0:
            raise ValueError("speed_smoothing_alpha must be in (0, 1]")
        if moving_speed_threshold <= 0.0:
            raise ValueError("moving_speed_threshold must be positive")
        if not 0.0 < moving_exit_ratio <= 1.0:
            raise ValueError("moving_exit_ratio must be in (0, 1]")
        if moving_enter_observations < 1:
            raise ValueError("moving_enter_observations must be at least 1")
        if smoothing_min_observation_seconds < 0.0:
            raise ValueError("smoothing_min_observation_seconds must not be negative")

        self._track_iou_threshold = track_iou_threshold
        self._track_max_age_seconds = track_max_age_seconds
        self._moving_speed_threshold = moving_speed_threshold
        self._moving_exit_ratio = moving_exit_ratio
        self._moving_enter_observations = moving_enter_observations
        self._speed_smoothing_alpha = speed_smoothing_alpha
        self._smoothing_window = smoothing_window
        self._smoothing_window_seconds = smoothing_window_seconds
        self._smoothing_min_observations = smoothing_min_observations
        self._smoothing_min_observation_seconds = smoothing_min_observation_seconds
        self._tracks: dict[int, _Track] = {}
        self._next_track_id = 1

    def update(
        self,
        observations: list[Observation],
        now: float,
        camera_shift: Point = (0.0, 0.0),
    ) -> list[SmoothedDetection]:
        self._prune_stale_tracks(now)
        existing_ids = set(self._tracks)
        predicted_boxes = self._predict_boxes(now, camera_shift)
        matched_tracks = self._assign_tracks(observations, now, predicted_boxes, camera_shift)

        matched_ids = {track.track_id for track in matched_tracks}
        for track_id in existing_ids:
            if track_id not in matched_ids:
                self._tracks[track_id].bbox = _shifted(self._tracks[track_id].bbox, camera_shift)

        results: list[SmoothedDetection] = []
        for observation, track in zip(observations, matched_tracks):
            label, confidence = self._evidence_for(observation, track)
            track.history.append((label, confidence, now))
            while track.history and now - track.history[0][2] > self._smoothing_window_seconds:
                track.history.popleft()

            activity, activity_confidence = self._smooth(track, now)
            results.append(
                SmoothedDetection(
                    track_id=track.track_id,
                    bbox=observation.bbox,
                    detection_confidence=observation.detection_confidence,
                    pose=observation.pose,
                    activity=activity,
                    activity_confidence=activity_confidence,
                )
            )
        return results

    def _prune_stale_tracks(self, now: float) -> None:
        stale_ids = [
            track_id
            for track_id, track in self._tracks.items()
            if now - track.last_seen > self._track_max_age_seconds
        ]
        for track_id in stale_ids:
            del self._tracks[track_id]

    def _predict_boxes(self, now: float, camera_shift: Point) -> dict[int, Box]:
        predicted: dict[int, Box] = {}
        for track_id, track in self._tracks.items():
            reach = min(max(0.0, now - track.last_seen), 0.50)
            center_x, center_y = _center(track.bbox)
            predicted_center_x = (
                center_x + camera_shift[0] + track.velocity[0] * reach
            )
            predicted_center_y = (
                center_y + camera_shift[1] + track.velocity[1] * reach
            )
            width = track.bbox[2] - track.bbox[0]
            height = track.bbox[3] - track.bbox[1]
            predicted[track_id] = (
                predicted_center_x - width / 2.0,
                predicted_center_y - height / 2.0,
                predicted_center_x + width / 2.0,
                predicted_center_y + height / 2.0,
            )
        return predicted

    def _assign_tracks(
        self,
        observations: list[Observation],
        now: float,
        predicted_boxes: dict[int, Box],
        camera_shift: Point,
    ) -> list[_Track]:
        candidates: list[tuple[float, int, int]] = []
        for observation_index, observation in enumerate(observations):
            for track_id, predicted_box in predicted_boxes.items():
                overlap = _iou(observation.bbox, predicted_box)
                if overlap >= self._track_iou_threshold:
                    candidates.append((overlap, observation_index, track_id))
        candidates.sort(key=lambda item: item[0], reverse=True)

        assigned_tracks: dict[int, _Track] = {}
        used_track_ids: set[int] = set()
        for _, observation_index, track_id in candidates:
            if observation_index in assigned_tracks or track_id in used_track_ids:
                continue
            track = self._tracks[track_id]
            self._update_track_motion(track, observations[observation_index].bbox, now, camera_shift)
            assigned_tracks[observation_index] = track
            used_track_ids.add(track_id)

        result: list[_Track] = []
        for observation_index, observation in enumerate(observations):
            track = assigned_tracks.get(observation_index)
            if track is None:
                track = _Track(
                    track_id=self._next_track_id,
                    bbox=observation.bbox,
                    first_seen=now,
                    last_seen=now,
                    history=deque(maxlen=self._smoothing_window),
                )
                self._tracks[track.track_id] = track
                self._next_track_id += 1
            result.append(track)
        return result

    def _update_track_motion(
        self, track: _Track, new_bbox: Box, now: float, camera_shift: Point
    ) -> None:
        elapsed = now - track.last_seen
        previous_center = _center(track.bbox)
        current_center = _center(new_bbox)
        displacement_x = current_center[0] - previous_center[0] - camera_shift[0]
        displacement_y = current_center[1] - previous_center[1] - camera_shift[1]
        previous_height = track.bbox[3] - track.bbox[1]
        current_height = new_bbox[3] - new_bbox[1]
        reference_height = max((previous_height + current_height) / 2.0, 1.0)

        if elapsed > 0.0:
            instant_speed = math.hypot(displacement_x, displacement_y) / reference_height / elapsed
            track.center_speed = (
                self._speed_smoothing_alpha * instant_speed
                + (1.0 - self._speed_smoothing_alpha) * track.center_speed
            )
            instant_velocity_x = displacement_x / elapsed
            instant_velocity_y = displacement_y / elapsed
            track.velocity = (
                self._speed_smoothing_alpha * instant_velocity_x
                + (1.0 - self._speed_smoothing_alpha) * track.velocity[0],
                self._speed_smoothing_alpha * instant_velocity_y
                + (1.0 - self._speed_smoothing_alpha) * track.velocity[1],
            )

        if track.center_speed >= self._moving_speed_threshold:
            track.moving_above_streak += 1
        else:
            track.moving_above_streak = 0
        if (
            not track.moving_confirmed
            and track.moving_above_streak >= self._moving_enter_observations
        ):
            track.moving_confirmed = True
        if (
            track.moving_confirmed
            and track.center_speed < self._moving_speed_threshold * self._moving_exit_ratio
        ):
            track.moving_confirmed = False

        track.bbox = new_bbox
        track.last_seen = now

    def _evidence_for(self, observation: Observation, track: _Track) -> tuple[str, float]:
        if track.moving_confirmed:
            strength = _clamp(track.center_speed / self._moving_speed_threshold, 0.35, 1.0)
            return MOVING, strength
        return observation.posture, observation.posture_confidence

    def _smooth(self, track: _Track, now: float) -> tuple[str, float]:
        if now - track.first_seen < self._smoothing_min_observation_seconds:
            return UNKNOWN, 0.0
        if len(track.history) < self._smoothing_min_observations:
            return UNKNOWN, 0.0

        weights: dict[str, float] = {SITTING: 0.0, STANDING: 0.0, MOVING: 0.0, UNKNOWN: 0.0}
        for label, confidence, _ in track.history:
            if confidence <= 0.0:
                continue
            weights[label] = weights.get(label, 0.0) + confidence

        total = sum(weights.values())
        if total <= 0.0:
            return UNKNOWN, 0.0

        winner = max(weights, key=lambda label: weights[label])
        confidence = weights[winner] / total
        if winner == UNKNOWN:
            return UNKNOWN, 0.0
        return winner, round(confidence, 3)
