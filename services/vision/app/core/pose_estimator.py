"""Pose representation for the 17 COCO keypoints returned by YOLO Pose."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

KEYPOINT_NAMES: tuple[str, ...] = (
    "nose",
    "left_eye",
    "right_eye",
    "left_ear",
    "right_ear",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
)

KEYPOINT_INDEX = {name: index for index, name in enumerate(KEYPOINT_NAMES)}

SKELETON_EDGES: tuple[tuple[int, int], ...] = (
    (0, 1),
    (0, 2),
    (1, 3),
    (2, 4),
    (3, 5),
    (4, 6),
    (5, 7),
    (7, 9),
    (6, 8),
    (8, 10),
    (5, 6),
    (5, 11),
    (6, 12),
    (11, 12),
    (11, 13),
    (13, 15),
    (12, 14),
    (14, 16),
)


@dataclass(frozen=True)
class Pose:
    keypoints: np.ndarray

    def confidence(self, index: int) -> float:
        return float(self.keypoints[index, 2])

    def point(self, index: int) -> tuple[float, float]:
        return float(self.keypoints[index, 0]), float(self.keypoints[index, 1])

    def is_visible(self, index: int, threshold: float) -> bool:
        return self.confidence(index) >= threshold

    def visible_count(self, threshold: float) -> int:
        return int(np.count_nonzero(self.keypoints[:, 2] >= threshold))

    def is_complete(self, threshold: float, min_visible: int) -> bool:
        return self.visible_count(threshold) >= min_visible


class PoseEstimator:
    """Normalizes raw YOLO keypoint output into validated Pose objects.

    YOLO Pose estimates keypoints during person detection, so no second model
    is executed here. This class sanitizes model output and provides the
    canonical COCO keypoint layout and skeleton edges used by the rest of the
    pipeline.
    """

    def __init__(self, keypoint_confidence: float = 0.30, min_visible_keypoints: int = 5) -> None:
        self._keypoint_confidence = keypoint_confidence
        self._min_visible_keypoints = min_visible_keypoints

    @property
    def keypoint_confidence(self) -> float:
        return self._keypoint_confidence

    def estimate(self, raw_keypoints: np.ndarray) -> Pose:
        keypoints = np.array(raw_keypoints, dtype=np.float32, copy=True)
        if keypoints.shape != (len(KEYPOINT_NAMES), 3):
            raise ValueError(
                f"Expected keypoints with shape ({len(KEYPOINT_NAMES)}, 3), got {keypoints.shape}"
            )
        invalid = ~np.isfinite(keypoints).all(axis=1)
        keypoints[invalid] = 0.0
        keypoints[:, 2] = np.clip(keypoints[:, 2], 0.0, 1.0)
        return Pose(keypoints=keypoints)

    def is_complete(self, pose: Pose) -> bool:
        return pose.is_complete(self._keypoint_confidence, self._min_visible_keypoints)
