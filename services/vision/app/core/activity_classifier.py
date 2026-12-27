"""Rule-based posture classification from COCO pose keypoints.

The classifier only estimates body configuration (sitting vs standing) and
returns ``unknown`` when the pose is incomplete, implausible, or ambiguous.
It never infers attention, emotion, or behavior.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .pose_estimator import KEYPOINT_INDEX, Pose

SITTING = "sitting"
STANDING = "standing"
UNKNOWN = "unknown"

LEFT_SHOULDER = KEYPOINT_INDEX["left_shoulder"]
RIGHT_SHOULDER = KEYPOINT_INDEX["right_shoulder"]
LEFT_HIP = KEYPOINT_INDEX["left_hip"]
RIGHT_HIP = KEYPOINT_INDEX["right_hip"]
LEFT_KNEE = KEYPOINT_INDEX["left_knee"]
RIGHT_KNEE = KEYPOINT_INDEX["right_knee"]
LEFT_ANKLE = KEYPOINT_INDEX["left_ankle"]
RIGHT_ANKLE = KEYPOINT_INDEX["right_ankle"]

LEG_CHAINS: tuple[tuple[int, int, int], ...] = (
    (LEFT_HIP, LEFT_KNEE, LEFT_ANKLE),
    (RIGHT_HIP, RIGHT_KNEE, RIGHT_ANKLE),
)


@dataclass(frozen=True)
class Classification:
    activity: str
    confidence: float


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _angle_degrees(first: tuple[float, float], vertex: tuple[float, float], third: tuple[float, float]) -> float:
    ax, ay = first[0] - vertex[0], first[1] - vertex[1]
    bx, by = third[0] - vertex[0], third[1] - vertex[1]
    norm_product = math.hypot(ax, ay) * math.hypot(bx, by)
    if norm_product == 0.0:
        return 0.0
    cosine = _clamp((ax * bx + ay * by) / norm_product, -1.0, 1.0)
    return math.degrees(math.acos(cosine))


class ActivityClassifier:
    def __init__(
        self,
        keypoint_confidence: float = 0.30,
        min_visible_keypoints: int = 5,
        sitting_knee_angle: float = 130.0,
        standing_knee_angle: float = 150.0,
        sitting_thigh_down_ratio: float = 0.45,
        standing_thigh_down_ratio: float = 0.60,
        standing_shin_down_ratio: float = 0.50,
        min_torso_vertical_ratio: float = 0.50,
        min_torso_pixels: float = 8.0,
        min_activity_confidence: float = 0.55,
        min_activity_margin: float = 0.15,
    ) -> None:
        if sitting_knee_angle >= standing_knee_angle:
            raise ValueError("sitting_knee_angle must be smaller than standing_knee_angle")
        if sitting_thigh_down_ratio >= standing_thigh_down_ratio:
            raise ValueError("sitting_thigh_down_ratio must be smaller than standing_thigh_down_ratio")
        if not 0.0 < min_activity_confidence <= 1.0:
            raise ValueError("min_activity_confidence must be in (0, 1]")
        if min_activity_margin <= 0.0:
            raise ValueError("min_activity_margin must be positive")
        self._keypoint_confidence = keypoint_confidence
        self._min_visible_keypoints = min_visible_keypoints
        self._sitting_knee_angle = sitting_knee_angle
        self._standing_knee_angle = standing_knee_angle
        self._sitting_thigh_down_ratio = sitting_thigh_down_ratio
        self._standing_thigh_down_ratio = standing_thigh_down_ratio
        self._standing_shin_down_ratio = standing_shin_down_ratio
        self._min_torso_vertical_ratio = min_torso_vertical_ratio
        self._min_torso_pixels = min_torso_pixels
        self._min_activity_confidence = min_activity_confidence
        self._min_activity_margin = min_activity_margin

    def classify(self, pose: Pose) -> Classification:
        if not pose.is_complete(self._keypoint_confidence, self._min_visible_keypoints):
            return Classification(UNKNOWN, 0.0)

        torso_indices = (LEFT_SHOULDER, RIGHT_SHOULDER, LEFT_HIP, RIGHT_HIP)
        if not all(pose.is_visible(index, self._keypoint_confidence) for index in torso_indices):
            return Classification(UNKNOWN, 0.0)

        shoulder_mid = self._midpoint(pose, LEFT_SHOULDER, RIGHT_SHOULDER)
        hip_mid = self._midpoint(pose, LEFT_HIP, RIGHT_HIP)
        torso_dx = hip_mid[0] - shoulder_mid[0]
        torso_dy = hip_mid[1] - shoulder_mid[1]
        torso_length = math.hypot(torso_dx, torso_dy)
        if torso_length < self._min_torso_pixels:
            return Classification(UNKNOWN, 0.0)

        torso_vertical_ratio = torso_dy / torso_length
        if torso_vertical_ratio < self._min_torso_vertical_ratio:
            return Classification(UNKNOWN, 0.0)

        leg_scores = self._leg_scores(pose)
        if not leg_scores:
            return Classification(UNKNOWN, 0.0)

        standing = sum(score[0] for score in leg_scores) / len(leg_scores)
        sitting = sum(score[1] for score in leg_scores) / len(leg_scores)

        if abs(standing - sitting) < self._min_activity_margin:
            return Classification(UNKNOWN, _clamp(1.0 - max(standing, sitting)))

        if standing >= sitting:
            winner_label, winner_score = STANDING, standing
        else:
            winner_label, winner_score = SITTING, sitting

        if winner_score < self._min_activity_confidence:
            return Classification(UNKNOWN, _clamp(1.0 - winner_score))

        separation = _clamp(abs(standing - sitting) / (2.0 * self._min_activity_margin))
        confidence = _clamp(winner_score * (0.7 + 0.3 * separation))
        return Classification(winner_label, round(confidence, 3))

    def _leg_scores(self, pose: Pose) -> list[tuple[float, float]]:
        scores: list[tuple[float, float]] = []
        angle_span = self._standing_knee_angle - self._sitting_knee_angle
        thigh_span = self._standing_thigh_down_ratio - self._sitting_thigh_down_ratio

        for hip_index, knee_index, ankle_index in LEG_CHAINS:
            if not all(
                pose.is_visible(index, self._keypoint_confidence)
                for index in (hip_index, knee_index, ankle_index)
            ):
                continue

            hip = pose.point(hip_index)
            knee = pose.point(knee_index)
            ankle = pose.point(ankle_index)
            thigh_dx, thigh_dy = knee[0] - hip[0], knee[1] - hip[1]
            shin_dx, shin_dy = ankle[0] - knee[0], ankle[1] - knee[1]
            thigh_length = math.hypot(thigh_dx, thigh_dy)
            shin_length = math.hypot(shin_dx, shin_dy)
            if thigh_length < self._min_torso_pixels or shin_length < self._min_torso_pixels:
                continue

            knee_angle = _angle_degrees(hip, knee, ankle)
            angle_extension = _clamp((knee_angle - self._sitting_knee_angle) / angle_span)
            thigh_down_ratio = thigh_dy / thigh_length
            shin_down_ratio = shin_dy / shin_length
            thigh_down_score = _clamp(
                (thigh_down_ratio - self._sitting_thigh_down_ratio) / thigh_span
            )
            shin_down_score = _clamp(shin_down_ratio / self._standing_shin_down_ratio)

            standing_score = (
                0.45 * angle_extension
                + 0.35 * thigh_down_score
                + 0.20 * shin_down_score
            )
            sitting_score = 0.55 * (1.0 - angle_extension) + 0.45 * (1.0 - thigh_down_score)
            scores.append((standing_score, sitting_score))

        return scores

    @staticmethod
    def _midpoint(pose: Pose, first_index: int, second_index: int) -> tuple[float, float]:
        first = pose.point(first_index)
        second = pose.point(second_index)
        return (first[0] + second[0]) / 2.0, (first[1] + second[1]) / 2.0
