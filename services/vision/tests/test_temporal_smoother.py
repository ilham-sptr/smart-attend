import numpy as np

from app.core.activity_classifier import SITTING, STANDING, UNKNOWN
from app.core.pose_estimator import Pose
from app.core.temporal_smoother import MOVING, Observation, TemporalSmoother


def make_observation(bbox=(100, 100, 180, 300), posture=STANDING, confidence=0.9) -> Observation:
    return Observation(
        bbox=bbox,
        detection_confidence=0.9,
        pose=Pose(keypoints=np.zeros((17, 3), dtype=np.float32)),
        posture=posture,
        posture_confidence=confidence,
    )


def test_stable_detection_waits_for_minimum_observation_duration():
    smoother = TemporalSmoother(smoothing_min_observation_seconds=0.4)
    labels = []
    for step in range(6):
        results = smoother.update([make_observation()], now=step * 0.1)
        labels.append(results[0].activity)
    assert labels[:4] == [UNKNOWN, UNKNOWN, UNKNOWN, UNKNOWN]
    assert labels[4] == STANDING
    assert results[0].activity_confidence == 1.0


def test_single_noisy_frame_does_not_flip_label():
    smoother = TemporalSmoother(smoothing_min_observation_seconds=0.0, smoothing_window=8)
    for step in range(5):
        result = smoother.update([make_observation(posture=SITTING)], now=step * 0.1)[0]
    assert result.activity == SITTING

    result = smoother.update([make_observation(posture=STANDING)], now=0.5)[0]
    assert result.activity == SITTING
    assert result.activity_confidence < 1.0


def test_worker_walking_fast_is_classified_as_moving():
    smoother = TemporalSmoother(
        smoothing_min_observation_seconds=0.4,
        moving_speed_threshold=0.6,
    )
    result = None
    for step in range(6):
        x_offset = step * 30
        bbox = (100 + x_offset, 100, 180 + x_offset, 200)
        result = smoother.update([make_observation(bbox=bbox, posture=STANDING)], now=step * 0.1)[0]
        assert result.track_id == 1
    assert result.activity == MOVING


def test_stationary_person_is_not_moving():
    smoother = TemporalSmoother(smoothing_min_observation_seconds=0.4)
    result = None
    for step in range(6):
        jittered_bbox = (100, 100 + (step % 2), 180, 300 + (step % 2))
        result = smoother.update([make_observation(bbox=jittered_bbox)], now=step * 0.1)[0]
    assert result.activity == STANDING


def test_multiple_people_get_distinct_track_ids():
    smoother = TemporalSmoother(smoothing_min_observation_seconds=0.0)
    observations = [
        make_observation(bbox=(50, 100, 130, 300)),
        make_observation(bbox=(400, 100, 480, 300)),
    ]
    first_results = smoother.update(observations, now=0.0)
    second_results = smoother.update(observations, now=0.1)
    first_ids = [result.track_id for result in first_results]
    second_ids = [result.track_id for result in second_results]
    assert first_ids == [1, 2]
    assert second_ids == [1, 2]


def test_expired_track_is_replaced_after_max_age():
    smoother = TemporalSmoother(
        track_max_age_seconds=0.5,
        smoothing_min_observation_seconds=0.0,
    )
    first = smoother.update([make_observation()], now=0.0)[0]
    stale = smoother.update([], now=1.0)
    second = smoother.update([make_observation()], now=1.0)[0]
    assert stale == []
    assert first.track_id == 1
    assert second.track_id == 2


def test_unknown_posture_with_zero_confidence_stays_unknown():
    smoother = TemporalSmoother(smoothing_min_observation_seconds=0.0)
    result = None
    for step in range(5):
        result = smoother.update(
            [make_observation(posture=UNKNOWN, confidence=0.0)], now=step * 0.1
        )[0]
    assert result.activity == UNKNOWN
    assert result.activity_confidence == 0.0


def test_camera_pan_compensation_prevents_false_moving():
    smoother = TemporalSmoother(
        smoothing_min_observation_seconds=0.0,
        smoothing_window_seconds=0.2,
        smoothing_min_observations=2,
        moving_speed_threshold=0.6,
        moving_enter_observations=2,
    )
    result = None
    for step in range(6):
        offset = 15 * step
        bbox = (100 + offset, 100, 180 + offset, 300)
        result = smoother.update(
            [make_observation(bbox=bbox)], now=step * 0.1, camera_shift=(15.0, 0.0)
        )[0]
    assert result.activity == STANDING

    uncompensated = TemporalSmoother(
        smoothing_min_observation_seconds=0.0,
        smoothing_window_seconds=0.2,
        smoothing_min_observations=2,
        moving_speed_threshold=0.6,
        moving_enter_observations=2,
    )
    for step in range(6):
        offset = 15 * step
        bbox = (100 + offset, 100, 180 + offset, 300)
        result = uncompensated.update([make_observation(bbox=bbox)], now=step * 0.1)[0]
    assert result.activity == MOVING


def test_moving_requires_confirmation_and_uses_hysteresis_to_exit():
    smoother = TemporalSmoother(
        smoothing_min_observation_seconds=0.0,
        smoothing_window_seconds=0.15,
        smoothing_min_observations=2,
        moving_speed_threshold=0.6,
        moving_exit_ratio=0.5,
        moving_enter_observations=2,
    )
    smoother.update([make_observation(bbox=(100, 100, 180, 300))], now=0.0)
    single_burst = smoother.update(
        [make_observation(bbox=(130, 100, 210, 300))], now=0.1
    )[0]
    assert single_burst.activity != MOVING
    assert smoother._tracks[1].moving_confirmed is False

    smoother = TemporalSmoother(
        smoothing_min_observation_seconds=0.0,
        smoothing_window_seconds=0.15,
        smoothing_min_observations=2,
        moving_speed_threshold=0.6,
        moving_exit_ratio=0.5,
        moving_enter_observations=2,
    )
    smoother.update([make_observation(bbox=(100, 100, 180, 300))], now=0.0)
    smoother.update([make_observation(bbox=(130, 100, 210, 300))], now=0.1)
    confirmed = smoother.update([make_observation(bbox=(160, 100, 240, 300))], now=0.2)[0]
    assert confirmed.activity == MOVING

    x = 160
    for frame_index in range(8):
        x += 9
        in_band = smoother.update(
            [make_observation(bbox=(x, 100, x + 80, 300))],
            now=round(0.3 + frame_index * 0.1, 2),
        )[0]
    assert smoother._tracks[1].center_speed < 0.6
    assert smoother._tracks[1].center_speed > 0.3
    assert smoother._tracks[1].moving_confirmed is True
    assert in_band.activity == MOVING

    for hold_index in range(4):
        result = smoother.update(
            [make_observation(bbox=(x, 100, x + 80, 300))],
            now=round(1.1 + hold_index * 0.1, 2),
        )[0]
    assert smoother._tracks[1].moving_confirmed is False
    assert result.activity == STANDING


def test_stale_track_is_reassociated_using_velocity_prediction():
    smoother = TemporalSmoother(
        smoothing_min_observation_seconds=0.0,
        track_max_age_seconds=1.2,
    )
    for step in range(5):
        bbox = (100 + 14 * step, 100, 180 + 14 * step, 300)
        result = smoother.update([make_observation(bbox=bbox)], now=step * 0.1)[0]
    assert result.track_id == 1

    for empty_step in range(5, 9):
        assert smoother.update([], now=empty_step * 0.1) == []

    x = 100 + 14 * 9
    reappeared = smoother.update(
        [make_observation(bbox=(x, 100, x + 80, 300))], now=0.9
    )[0]
    assert reappeared.track_id == 1


def test_smoothing_history_is_bounded_by_time_window():
    smoother = TemporalSmoother(
        smoothing_min_observation_seconds=0.0,
        smoothing_window=100,
        smoothing_window_seconds=0.3,
        smoothing_min_observations=2,
    )
    for step in range(3):
        older = smoother.update(
            [make_observation(posture=SITTING)], now=step * 0.1
        )[0]
    assert older.activity == SITTING

    smoother.update([make_observation(posture=STANDING)], now=0.5)
    newer = smoother.update([make_observation(posture=STANDING)], now=0.6)[0]
    assert newer.activity == STANDING


def test_new_track_is_not_shifted_twice_by_camera_pan():
    smoother = TemporalSmoother(smoothing_min_observation_seconds=0.0)
    first = smoother.update(
        [make_observation(bbox=(100, 100, 180, 300))],
        now=0.0,
        camera_shift=(40.0, 0.0),
    )[0]
    second = smoother.update(
        [make_observation(bbox=(140, 100, 220, 300))],
        now=0.1,
        camera_shift=(40.0, 0.0),
    )[0]
    assert first.track_id == 1
    assert second.track_id == 1
