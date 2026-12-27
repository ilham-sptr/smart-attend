from pathlib import Path

import cv2
import pytest
import ultralytics

from app.config import DEFAULT_MODEL_PATH
from app.core.activity_classifier import SITTING, STANDING, UNKNOWN, ActivityClassifier
from app.core.detector import PersonDetector
from app.core.pose_estimator import PoseEstimator


@pytest.fixture(scope="module")
def bus_frame():
    asset = Path(ultralytics.__file__).parent / "assets" / "bus.jpg"
    if not asset.exists():
        pytest.skip("Ultralytics sample asset bus.jpg is not available")
    frame = cv2.imread(str(asset))
    if frame is None:
        pytest.skip("Could not read Ultralytics sample asset bus.jpg")
    return frame


@pytest.fixture(scope="module")
def detector():
    if not DEFAULT_MODEL_PATH.exists():
        pytest.skip(f"Model weights not found at {DEFAULT_MODEL_PATH}")
    return PersonDetector(DEFAULT_MODEL_PATH, confidence=0.35, image_size=640, device="cpu")


def test_bus_frame_detects_multiple_people_with_boxes_and_keypoints(bus_frame, detector):
    detections = detector.detect(bus_frame)
    assert len(detections) >= 2
    for detection in detections:
        x1, y1, x2, y2 = detection.bbox
        assert x2 > x1
        assert y2 > y1
        assert 0.35 <= detection.confidence <= 1.0
        assert detection.keypoints.shape == (17, 3)


def test_detections_produce_poses_and_valid_activity_labels(bus_frame, detector):
    pose_estimator = PoseEstimator()
    classifier = ActivityClassifier()
    detections = detector.detect(bus_frame)
    assert detections, "Expected at least one person in the bus sample"

    labels = set()
    for detection in detections:
        pose = pose_estimator.estimate(detection.keypoints)
        result = classifier.classify(pose)
        assert result.activity in {SITTING, STANDING, UNKNOWN}
        assert 0.0 <= result.confidence <= 1.0
        labels.add(result.activity)
    assert labels
