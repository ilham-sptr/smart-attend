import cv2
import numpy as np
import pytest

from app.core.camera_motion import CameraMotionEstimator


def textured_frame(seed: int = 7, size=(480, 640)) -> np.ndarray:
    height, width = size
    rng = np.random.default_rng(seed)
    noise = rng.integers(0, 255, size=(height // 8, width // 8), dtype=np.uint8)
    base = cv2.resize(noise, (width, height), interpolation=cv2.INTER_CUBIC)
    base = cv2.GaussianBlur(base, (5, 5), 1.2)
    for x in range(20, width, 37):
        cv2.line(base, (x, 10), (x - 15, height - 10), int(rng.integers(0, 255)), 1)
    for y in range(20, height, 41):
        cv2.line(base, (10, y), (width - 10, y + 7), int(rng.integers(0, 255)), 1)
    return base


def test_static_scene_has_no_camera_shift():
    estimator = CameraMotionEstimator()
    frame = textured_frame()
    shift = estimator.estimate(frame, frame.copy(), [], [])
    assert abs(shift[0]) < 0.5
    assert abs(shift[1]) < 0.5


def test_global_translation_is_estimated_from_background_flow():
    estimator = CameraMotionEstimator()
    previous = textured_frame()
    matrix = np.float32([[1, 0, 10], [0, 1, 6]])
    current = cv2.warpAffine(
        previous, matrix, (previous.shape[1], previous.shape[0]), borderMode=cv2.BORDER_REFLECT
    )
    shift = estimator.estimate(previous, current, [], [])
    assert shift[0] == pytest.approx(10.0, abs=1.0)
    assert shift[1] == pytest.approx(6.0, abs=1.0)


def test_masked_person_box_is_excluded_from_flow():
    estimator = CameraMotionEstimator(min_tracked=6)
    previous = textured_frame()
    height, width = previous.shape
    matrix = np.float32([[1, 0, 9], [0, 1, 0]])
    current = cv2.warpAffine(
        previous, matrix, (width, height), borderMode=cv2.BORDER_REFLECT
    )
    cv2.rectangle(current, (200, 100), (360, 380), (0, 0, 0), -1)
    shift = estimator.estimate(
        previous, current, [(190, 90, 370, 390)], [(210, 90, 390, 390)]
    )
    assert shift[0] == pytest.approx(9.0, abs=1.5)
    assert abs(shift[1]) < 1.0


def test_disabled_estimator_returns_zero_shift():
    estimator = CameraMotionEstimator(enabled=False)
    previous = textured_frame()
    current = np.zeros_like(previous)
    assert estimator.estimate(previous, current, [], []) == (0.0, 0.0)
