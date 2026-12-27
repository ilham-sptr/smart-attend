import numpy as np
import pytest

from app.core.activity_classifier import (
    SITTING,
    STANDING,
    UNKNOWN,
    ActivityClassifier,
)
from app.core.pose_estimator import KEYPOINT_INDEX, Pose, PoseEstimator


def make_pose(points: dict[str, tuple[float, float]], default_confidence: float = 0.0) -> Pose:
    keypoints = np.zeros((17, 3), dtype=np.float32)
    for name, (x, y) in points.items():
        index = KEYPOINT_INDEX[name]
        keypoints[index] = (x, y, 0.9)
    if default_confidence > 0.0:
        hidden = keypoints[:, 2] == 0.0
        keypoints[hidden, 2] = default_confidence
    return Pose(keypoints=keypoints)


def classifier(**overrides) -> ActivityClassifier:
    return ActivityClassifier(**overrides)


def test_standing_pose_is_classified_as_standing():
    pose = make_pose(
        {
            "left_shoulder": (100, 100),
            "right_shoulder": (140, 100),
            "left_hip": (105, 200),
            "right_hip": (135, 200),
            "left_knee": (105, 300),
            "right_knee": (135, 300),
            "left_ankle": (105, 400),
            "right_ankle": (135, 400),
        }
    )
    result = classifier().classify(pose)
    assert result.activity == STANDING
    assert result.confidence >= 0.9


def test_sitting_pose_is_classified_as_sitting():
    pose = make_pose(
        {
            "left_shoulder": (100, 150),
            "right_shoulder": (140, 150),
            "left_hip": (105, 250),
            "right_hip": (135, 250),
            "left_knee": (205, 255),
            "right_knee": (235, 255),
            "left_ankle": (205, 355),
            "right_ankle": (235, 355),
        }
    )
    result = classifier().classify(pose)
    assert result.activity == SITTING
    assert result.confidence >= 0.9


def test_incomplete_pose_returns_unknown():
    pose = make_pose(
        {
            "left_shoulder": (100, 100),
            "right_shoulder": (140, 100),
            "left_hip": (105, 200),
            "right_hip": (135, 200),
        }
    )
    result = classifier().classify(pose)
    assert result.activity == UNKNOWN
    assert result.confidence == 0.0


def test_hidden_lower_body_returns_unknown():
    pose = make_pose(
        {
            "left_shoulder": (100, 100),
            "right_shoulder": (140, 100),
            "left_hip": (105, 200),
            "right_hip": (135, 200),
            "left_knee": (105, 300),
            "right_knee": (135, 300),
        }
    )
    result = classifier().classify(pose)
    assert result.activity == UNKNOWN


def test_low_keypoint_confidence_returns_unknown():
    pose = make_pose(
        {
            "left_shoulder": (100, 100),
            "right_shoulder": (140, 100),
            "left_hip": (105, 200),
            "right_hip": (135, 200),
            "left_knee": (105, 300),
            "right_knee": (135, 300),
            "left_ankle": (105, 400),
            "right_ankle": (135, 400),
        }
    )
    keypoints = pose.keypoints.copy()
    keypoints[:, 2] = 0.1
    result = classifier().classify(Pose(keypoints=keypoints))
    assert result.activity == UNKNOWN


def test_horizontal_torso_is_unknown():
    pose = make_pose(
        {
            "left_shoulder": (100, 100),
            "right_shoulder": (140, 100),
            "left_hip": (240, 105),
            "right_hip": (240, 135),
            "left_knee": (240, 205),
            "right_knee": (275, 205),
            "left_ankle": (240, 305),
            "right_ankle": (240, 305),
        }
    )
    result = classifier().classify(pose)
    assert result.activity == UNKNOWN


def test_ambiguous_leg_configuration_is_unknown_by_default():
    pose = make_pose(
        {
            "left_shoulder": (100, 100),
            "right_shoulder": (140, 100),
            "left_hip": (110, 200),
            "right_hip": (130, 200),
            "left_knee": (196.6, 250),
            "right_knee": (216.6, 250),
            "left_ankle": (230.8, 344),
            "right_ankle": (250.8, 344),
        }
    )
    result = classifier().classify(pose)
    assert result.activity == UNKNOWN


def test_activity_margin_threshold_is_configurable():
    pose = make_pose(
        {
            "left_shoulder": (100, 100),
            "right_shoulder": (140, 100),
            "left_hip": (110, 200),
            "right_hip": (130, 200),
            "left_knee": (196.6, 250),
            "right_knee": (216.6, 250),
            "left_ankle": (230.8, 344),
            "right_ankle": (250.8, 344),
        }
    )
    result = classifier(min_activity_margin=0.01, min_activity_confidence=0.5).classify(pose)
    assert result.activity == SITTING


def test_pose_estimator_sanitizes_invalid_keypoints():
    raw = np.full((17, 3), np.nan, dtype=np.float32)
    raw[5] = (10.0, 20.0, 1.5)
    pose = PoseEstimator().estimate(raw)
    assert np.isfinite(pose.keypoints).all()
    assert pose.confidence(5) == 1.0
    assert pose.confidence(0) == 0.0


def test_classifier_rejects_invalid_confidence_and_margin():
    with pytest.raises(ValueError):
        ActivityClassifier(min_activity_confidence=0.0)
    with pytest.raises(ValueError):
        ActivityClassifier(min_activity_confidence=1.5)
    with pytest.raises(ValueError):
        ActivityClassifier(min_activity_margin=0.0)


def test_confidence_is_calibrated_by_distance_from_margin_threshold():
    pose = make_pose(
        {
            "left_shoulder": (100, 100),
            "right_shoulder": (140, 100),
            "left_hip": (110, 200),
            "right_hip": (130, 200),
            "left_knee": (196.6, 250),
            "right_knee": (216.6, 250),
            "left_ankle": (230.8, 344),
            "right_ankle": (250.8, 344),
        }
    )
    tight = classifier(
        min_activity_margin=0.01, min_activity_confidence=0.5
    ).classify(pose)
    loose = classifier(
        min_activity_margin=0.03, min_activity_confidence=0.5
    ).classify(pose)
    assert tight.activity == SITTING
    assert loose.activity == SITTING
    assert 0.0 < loose.confidence < tight.confidence <= 1.0
