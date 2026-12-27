"""Phase 1 local computer vision demo: webcam + YOLO Pose + activity overlay."""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

from app.config import VisionConfig
from app.core.activity_classifier import ActivityClassifier
from app.core.camera_motion import CameraMotionEstimator
from app.core.detector import PersonDetector
from app.core.pose_estimator import SKELETON_EDGES, Pose, PoseEstimator
from app.core.temporal_smoother import Observation, SmoothedDetection, TemporalSmoother

WINDOW_NAME = "Smart Attend - Phase 1 PoC"
ACTIVITY_COLORS = {
    "sitting": (255, 170, 0),
    "standing": (0, 170, 0),
    "moving": (0, 140, 255),
    "unknown": (150, 150, 150),
}
SKELETON_COLOR = (0, 220, 255)
KEYPOINT_COLOR = (255, 255, 255)
LABEL_TEXT_COLOR = (255, 255, 255)
HUD_BACKGROUND = (35, 35, 35)
HUD_TEXT_COLOR = (240, 240, 240)
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


class FrameProcessor:
    def __init__(self, config: VisionConfig) -> None:
        self._detector = PersonDetector(
            model_path=config.model_path,
            confidence=config.detection_confidence,
            iou_threshold=config.iou_threshold,
            image_size=config.image_size,
            device=config.device,
        )
        self._pose_estimator = PoseEstimator(
            keypoint_confidence=config.keypoint_confidence,
            min_visible_keypoints=config.min_visible_keypoints,
        )
        self._classifier = ActivityClassifier(
            keypoint_confidence=config.keypoint_confidence,
            min_visible_keypoints=config.min_visible_keypoints,
            sitting_knee_angle=config.sitting_knee_angle,
            standing_knee_angle=config.standing_knee_angle,
            sitting_thigh_down_ratio=config.sitting_thigh_down_ratio,
            standing_thigh_down_ratio=config.standing_thigh_down_ratio,
            standing_shin_down_ratio=config.standing_shin_down_ratio,
            min_torso_vertical_ratio=config.min_torso_vertical_ratio,
            min_torso_pixels=config.min_torso_pixels,
            min_activity_confidence=config.min_activity_confidence,
            min_activity_margin=config.min_activity_margin,
        )
        self._smoother = TemporalSmoother(
            track_iou_threshold=config.track_iou_threshold,
            track_max_age_seconds=config.track_max_age_seconds,
            moving_speed_threshold=config.moving_speed_threshold,
            moving_exit_ratio=config.moving_exit_ratio,
            moving_enter_observations=config.moving_enter_observations,
            speed_smoothing_alpha=config.speed_smoothing_alpha,
            smoothing_window=config.smoothing_window,
            smoothing_window_seconds=config.smoothing_window_seconds,
            smoothing_min_observations=config.smoothing_min_observations,
            smoothing_min_observation_seconds=config.smoothing_min_observation_seconds,
        )
        self._camera_motion = CameraMotionEstimator(enabled=config.camera_motion_compensation)
        self._previous_gray: np.ndarray | None = None
        self._previous_boxes: list[tuple[float, float, float, float]] = []
        self.last_inference_seconds = 0.0
        self.last_camera_shift: tuple[float, float] = (0.0, 0.0)

    def process(self, frame: np.ndarray, now: float) -> list[SmoothedDetection]:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        inference_start = time.perf_counter()
        raw_detections = self._detector.detect(frame)
        self.last_inference_seconds = time.perf_counter() - inference_start

        current_boxes = [detection.bbox for detection in raw_detections]
        if self._previous_gray is not None:
            camera_shift = self._camera_motion.estimate(
                self._previous_gray, gray, self._previous_boxes, current_boxes
            )
        else:
            camera_shift = (0.0, 0.0)
        self.last_camera_shift = camera_shift
        self._previous_gray = gray
        self._previous_boxes = current_boxes

        observations: list[Observation] = []
        for detection in raw_detections:
            pose = self._pose_estimator.estimate(detection.keypoints)
            posture = self._classifier.classify(pose)
            observations.append(
                Observation(
                    bbox=detection.bbox,
                    detection_confidence=detection.confidence,
                    pose=pose,
                    posture=posture.activity,
                    posture_confidence=posture.confidence,
                )
            )
        return self._smoother.update(observations, now, camera_shift=camera_shift)


def draw_skeleton(frame: np.ndarray, pose: Pose, keypoint_confidence: float) -> None:
    for first, second in SKELETON_EDGES:
        if pose.is_visible(first, keypoint_confidence) and pose.is_visible(second, keypoint_confidence):
            first_point = tuple(int(round(value)) for value in pose.point(first))
            second_point = tuple(int(round(value)) for value in pose.point(second))
            cv2.line(frame, first_point, second_point, SKELETON_COLOR, 2, cv2.LINE_AA)
    for index in range(len(pose.keypoints)):
        if pose.is_visible(index, keypoint_confidence):
            point = tuple(int(round(value)) for value in pose.point(index))
            cv2.circle(frame, point, 3, KEYPOINT_COLOR, -1, cv2.LINE_AA)


def draw_detections(frame: np.ndarray, detections: list[SmoothedDetection], keypoint_confidence: float) -> None:
    for detection in detections:
        color = ACTIVITY_COLORS.get(detection.activity, ACTIVITY_COLORS["unknown"])
        draw_skeleton(frame, detection.pose, keypoint_confidence)

        x1, y1, x2, y2 = (int(round(value)) for value in detection.bbox)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2, cv2.LINE_AA)

        label = (
            f"ID {detection.track_id} {detection.activity} "
            f"{detection.activity_confidence:.0%}"
        )
        (text_width, text_height), baseline = cv2.getTextSize(
            label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
        )
        label_top = max(0, y1 - text_height - baseline - 6)
        cv2.rectangle(frame, (x1, label_top), (x1 + text_width + 8, y1), color, -1)
        cv2.putText(
            frame,
            label,
            (x1 + 4, y1 - baseline - 3),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            LABEL_TEXT_COLOR,
            1,
            cv2.LINE_AA,
        )


def draw_hud(frame: np.ndarray, detection_count: int, fps: float, source_label: str) -> None:
    text = f"People: {detection_count} | FPS: {fps:.1f} | {source_label} | q: quit"
    (text_width, text_height), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
    cv2.rectangle(frame, (0, 0), (text_width + 16, text_height + baseline + 14), HUD_BACKGROUND, -1)
    cv2.putText(
        frame,
        text,
        (8, text_height + 6),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        HUD_TEXT_COLOR,
        1,
        cv2.LINE_AA,
    )


def open_capture(source: int | str) -> cv2.VideoCapture:
    if isinstance(source, int):
        candidates = [cv2.CAP_DSHOW, cv2.CAP_ANY] if sys.platform.startswith("win") else [cv2.CAP_ANY]
        for backend in candidates:
            capture = cv2.VideoCapture(source, backend)
            if capture.isOpened():
                return capture
            capture.release()
        raise RuntimeError(
            f"Could not open webcam index {source}. Check camera permissions or try another source."
        )

    capture = cv2.VideoCapture(source)
    if not capture.isOpened():
        capture.release()
        raise RuntimeError(f"Could not open video source: {source}")
    return capture


def resolve_source(raw_source: str) -> int | str:
    if raw_source.lstrip("-").isdigit():
        return int(raw_source)
    path = Path(raw_source)
    if path.suffix.lower() in IMAGE_SUFFIXES:
        raise RuntimeError(
            "Image files are not supported by the live pipeline because temporal smoothing "
            "requires a sequence of frames. Use a webcam index or a video file."
        )
    if not path.exists():
        raise RuntimeError(f"Video source not found: {raw_source}")
    return str(path)


def run(args: argparse.Namespace) -> int:
    config = VisionConfig.from_env()
    if args.model:
        config = replace(config, model_path=Path(args.model).resolve())
        config.validate()
    source = resolve_source(args.source)
    max_frames = args.max_frames if args.max_frames > 0 else None

    processor = FrameProcessor(config)
    capture = open_capture(source)
    display_enabled = not args.no_display

    video_fps = 0.0
    if isinstance(source, str):
        measured_fps = capture.get(cv2.CAP_PROP_FPS)
        if measured_fps and 0.0 < measured_fps <= 240.0:
            video_fps = float(measured_fps)

    activity_counts: Counter[str] = Counter()
    frames_processed = 0
    detections_seen = 0
    max_people_in_frame = 0
    total_inference_seconds = 0.0
    consecutive_read_failures = 0
    wall_start = time.perf_counter()
    source_label = f"camera {source}" if isinstance(source, int) else Path(source).name

    if display_enabled:
        cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)

    try:
        while True:
            ok, frame = capture.read()
            if not ok or frame is None:
                if isinstance(source, int):
                    consecutive_read_failures += 1
                    if consecutive_read_failures >= 30:
                        raise RuntimeError("Webcam stopped returning frames (disconnected or blocked).")
                    continue
                break
            consecutive_read_failures = 0

            if video_fps > 0.0:
                frame_time = frames_processed / video_fps
            else:
                frame_time = time.monotonic() - wall_start

            detections = processor.process(frame, frame_time)
            total_inference_seconds += processor.last_inference_seconds

            frames_processed += 1
            detections_seen += len(detections)
            max_people_in_frame = max(max_people_in_frame, len(detections))
            for detection in detections:
                activity_counts[detection.activity] += 1

            elapsed = max(time.perf_counter() - wall_start, 1e-9)
            current_fps = frames_processed / elapsed
            draw_detections(frame, detections, config.keypoint_confidence)
            draw_hud(frame, len(detections), current_fps, source_label)

            if display_enabled:
                cv2.imshow(WINDOW_NAME, frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break

            if max_frames is not None and frames_processed >= max_frames:
                break
    finally:
        capture.release()
        if display_enabled:
            cv2.destroyAllWindows()

    elapsed_total = max(time.perf_counter() - wall_start, 1e-9)
    print("\n--- Phase 1 Computer Vision run summary ---")
    print(f"Source: {source_label}")
    print(f"Frames processed: {frames_processed}")
    print(f"Elapsed (wall clock): {elapsed_total:.2f}s")
    print(f"Throughput (wall clock): {frames_processed / elapsed_total:.2f} FPS")
    print(f"Mean inference time: {total_inference_seconds / max(frames_processed, 1) * 1000:.1f} ms/frame")
    print(f"Max people in one frame: {max_people_in_frame}")
    print(f"Total person detections (summed across frames): {detections_seen}")
    if activity_counts:
        for label in ("sitting", "standing", "moving", "unknown"):
            print(f"  {label}: {activity_counts.get(label, 0)}")
    else:
        print("  No person detections were produced.")
    print("Temporary track IDs are session-local and are not identity recognition.")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    config_default = VisionConfig.from_env()
    parser = argparse.ArgumentParser(
        description="Smart Attend Phase 1: webcam human detection, pose skeleton, and activity classification."
    )
    parser.add_argument(
        "--source",
        default=str(config_default.camera_index),
        help="Webcam index (default 0) or path to a video file.",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Path to the YOLO Pose weights file (defaults to SMART_ATTEND_MODEL_PATH).",
    )
    parser.add_argument(
        "--max-frames",
        type=int,
        default=0,
        help="Stop after this many frames (0 = run until quit or stream end).",
    )
    parser.add_argument(
        "--no-display",
        action="store_true",
        help="Run without opening an OpenCV window (useful for benchmarks and tests).",
    )
    return parser.parse_args(argv)


def _configure_console_encoding() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _configure_console_encoding()
    try:
        args = parse_args(argv)
        return run(args)
    except (RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
