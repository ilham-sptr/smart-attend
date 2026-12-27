"""Runtime configuration for the Phase 1 computer vision proof of concept."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

VISION_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_PATH = VISION_ROOT / "models" / "yolo11n-pose.pt"


def _env_str(name: str, default: str) -> str:
    value = os.environ.get(name)
    return value.strip() if value and value.strip() else default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got {raw!r}") from exc


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean (true/false), got {raw!r}")


@dataclass(frozen=True)
class VisionConfig:
    model_path: Path = DEFAULT_MODEL_PATH
    device: str = "cpu"
    camera_index: int = 0
    image_size: int = 512
    detection_confidence: float = 0.35
    iou_threshold: float = 0.45
    keypoint_confidence: float = 0.30
    min_visible_keypoints: int = 5

    sitting_knee_angle: float = 130.0
    standing_knee_angle: float = 150.0
    sitting_thigh_down_ratio: float = 0.45
    standing_thigh_down_ratio: float = 0.60
    standing_shin_down_ratio: float = 0.50
    min_torso_vertical_ratio: float = 0.50
    min_torso_pixels: float = 8.0
    min_activity_confidence: float = 0.55
    min_activity_margin: float = 0.15

    track_iou_threshold: float = 0.30
    track_max_age_seconds: float = 1.20
    camera_motion_compensation: bool = True
    moving_speed_threshold: float = 0.60
    moving_exit_ratio: float = 0.50
    moving_enter_observations: int = 2
    speed_smoothing_alpha: float = 0.50

    smoothing_window: int = 30
    smoothing_window_seconds: float = 1.0
    smoothing_min_observations: int = 2
    smoothing_min_observation_seconds: float = 0.40

    @classmethod
    def from_env(cls) -> "VisionConfig":
        model_raw = _env_str("SMART_ATTEND_MODEL_PATH", str(DEFAULT_MODEL_PATH))
        model_path = Path(model_raw)
        if not model_path.is_absolute():
            model_path = VISION_ROOT / model_path

        config = cls(
            model_path=model_path,
            device=_env_str("SMART_ATTEND_DEVICE", "cpu"),
            camera_index=_env_int("SMART_ATTEND_CAMERA_INDEX", 0),
            image_size=_env_int("SMART_ATTEND_IMAGE_SIZE", 512),
            detection_confidence=_env_float("SMART_ATTEND_DETECTION_CONFIDENCE", 0.35),
            iou_threshold=_env_float("SMART_ATTEND_IOU_THRESHOLD", 0.45),
            keypoint_confidence=_env_float("SMART_ATTEND_KEYPOINT_CONFIDENCE", 0.30),
            min_visible_keypoints=_env_int("SMART_ATTEND_MIN_VISIBLE_KEYPOINTS", 5),
            sitting_knee_angle=_env_float("SMART_ATTEND_SITTING_KNEE_ANGLE", 130.0),
            standing_knee_angle=_env_float("SMART_ATTEND_STANDING_KNEE_ANGLE", 150.0),
            sitting_thigh_down_ratio=_env_float("SMART_ATTEND_SITTING_THIGH_DOWN_RATIO", 0.45),
            standing_thigh_down_ratio=_env_float("SMART_ATTEND_STANDING_THIGH_DOWN_RATIO", 0.60),
            standing_shin_down_ratio=_env_float("SMART_ATTEND_STANDING_SHIN_DOWN_RATIO", 0.50),
            min_torso_vertical_ratio=_env_float("SMART_ATTEND_MIN_TORSO_VERTICAL_RATIO", 0.50),
            min_torso_pixels=_env_float("SMART_ATTEND_MIN_TORSO_PIXELS", 8.0),
            min_activity_confidence=_env_float("SMART_ATTEND_MIN_ACTIVITY_CONFIDENCE", 0.55),
            min_activity_margin=_env_float("SMART_ATTEND_MIN_ACTIVITY_MARGIN", 0.15),
            track_iou_threshold=_env_float("SMART_ATTEND_TRACK_IOU_THRESHOLD", 0.30),
            track_max_age_seconds=_env_float("SMART_ATTEND_TRACK_MAX_AGE_SECONDS", 1.20),
            camera_motion_compensation=_env_bool("SMART_ATTEND_CAMERA_MOTION_COMPENSATION", True),
            moving_speed_threshold=_env_float("SMART_ATTEND_MOVING_SPEED_THRESHOLD", 0.60),
            moving_exit_ratio=_env_float("SMART_ATTEND_MOVING_EXIT_RATIO", 0.50),
            moving_enter_observations=_env_int("SMART_ATTEND_MOVING_ENTER_OBSERVATIONS", 2),
            speed_smoothing_alpha=_env_float("SMART_ATTEND_SPEED_SMOOTHING_ALPHA", 0.50),
            smoothing_window=_env_int("SMART_ATTEND_SMOOTHING_WINDOW", 30),
            smoothing_window_seconds=_env_float("SMART_ATTEND_SMOOTHING_WINDOW_SECONDS", 1.0),
            smoothing_min_observations=_env_int("SMART_ATTEND_SMOOTHING_MIN_OBSERVATIONS", 2),
            smoothing_min_observation_seconds=_env_float(
                "SMART_ATTEND_SMOOTHING_MIN_OBSERVATION_SECONDS", 0.40
            ),
        )
        config.validate()
        return config

    def validate(self) -> None:
        if not 0.0 < self.detection_confidence < 1.0:
            raise ValueError("detection_confidence must be between 0 and 1")
        if not 0.0 < self.keypoint_confidence < 1.0:
            raise ValueError("keypoint_confidence must be between 0 and 1")
        if not 0.0 <= self.iou_threshold <= 1.0:
            raise ValueError("iou_threshold must be between 0 and 1")
        if self.image_size <= 0:
            raise ValueError("image_size must be positive")
        if self.smoothing_window < 1:
            raise ValueError("smoothing_window must be at least 1")
        if self.smoothing_window_seconds <= 0:
            raise ValueError("smoothing_window_seconds must be positive")
        if self.smoothing_min_observations < 1:
            raise ValueError("smoothing_min_observations must be at least 1")
        if not 0.0 < self.moving_exit_ratio <= 1.0:
            raise ValueError("moving_exit_ratio must be in (0, 1]")
        if self.moving_enter_observations < 1:
            raise ValueError("moving_enter_observations must be at least 1")
        if not 0.0 < self.speed_smoothing_alpha <= 1.0:
            raise ValueError("speed_smoothing_alpha must be in (0, 1]")
        if self.sitting_knee_angle >= self.standing_knee_angle:
            raise ValueError("sitting_knee_angle must be smaller than standing_knee_angle")
        if self.smoothing_min_observation_seconds < 0:
            raise ValueError("smoothing_min_observation_seconds must not be negative")
