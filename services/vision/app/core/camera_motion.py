"""Estimate global camera translation between consecutive frames.

Sparse optical flow is measured on background features (person boxes are
masked out) and the median displacement is used as the camera motion estimate.
This handles panning/tilting; it does not model zoom or rotation.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

Box = tuple[float, float, float, float]


class CameraMotionEstimator:
    def __init__(
        self,
        enabled: bool = True,
        max_corners: int = 150,
        quality_level: float = 0.01,
        min_distance: float = 12.0,
        min_tracked: int = 8,
        max_shift_ratio: float = 0.25,
        box_padding: int = 8,
    ) -> None:
        self._enabled = enabled
        self._max_corners = max_corners
        self._quality_level = quality_level
        self._min_distance = min_distance
        self._min_tracked = min_tracked
        self._max_shift_ratio = max_shift_ratio
        self._box_padding = box_padding

    def estimate(
        self,
        previous_gray: np.ndarray,
        current_gray: np.ndarray,
        previous_boxes: list[Box],
        current_boxes: list[Box],
    ) -> tuple[float, float]:
        if not self._enabled:
            return 0.0, 0.0
        if previous_gray.shape != current_gray.shape or previous_gray.size == 0:
            return 0.0, 0.0

        height, width = previous_gray.shape[:2]
        mask = np.full((height, width), 255, dtype=np.uint8)
        padding = self._box_padding
        for x1, y1, x2, y2 in list(previous_boxes) + list(current_boxes):
            left = max(0, int(x1) - padding)
            top = max(0, int(y1) - padding)
            right = min(width, int(x2) + padding)
            bottom = min(height, int(y2) + padding)
            if right > left and bottom > top:
                mask[top:bottom, left:right] = 0

        points = cv2.goodFeaturesToTrack(
            previous_gray,
            maxCorners=self._max_corners,
            qualityLevel=self._quality_level,
            minDistance=self._min_distance,
            mask=mask,
            blockSize=7,
        )
        if points is None or len(points) == 0:
            return 0.0, 0.0

        next_points, status, _ = cv2.calcOpticalFlowPyrLK(
            previous_gray,
            current_gray,
            points,
            None,
            winSize=(21, 21),
            maxLevel=3,
            criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01),
        )
        if next_points is None or status is None:
            return 0.0, 0.0

        valid = status.reshape(-1) == 1
        if int(np.count_nonzero(valid)) < self._min_tracked:
            return 0.0, 0.0

        shifts = next_points.reshape(-1, 2)[valid] - points.reshape(-1, 2)[valid]
        shifts = shifts[np.isfinite(shifts).all(axis=1)]
        if len(shifts) < self._min_tracked:
            return 0.0, 0.0

        median_shift = np.median(shifts, axis=0)
        max_shift = self._max_shift_ratio * min(height, width)
        if math.hypot(float(median_shift[0]), float(median_shift[1])) > max_shift:
            return 0.0, 0.0
        return float(median_shift[0]), float(median_shift[1])
