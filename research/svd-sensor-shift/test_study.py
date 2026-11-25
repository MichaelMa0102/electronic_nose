import numpy as np

from run_study import remove_direction, segment_mean_slope


def test_segment_mean_slope_recovers_linear_signal():
    t = np.arange(1440, dtype=float) / 10.0
    raw = np.vstack([2.0 * t + 3.0, -0.5 * t + 7.0])
    features = segment_mean_slope(raw)
    np.testing.assert_allclose(features[0, 1::2], 2.0, atol=1e-5)
    np.testing.assert_allclose(features[1, 1::2], -0.5, atol=1e-5)


def test_remove_direction_eliminates_mean_shift_projection():
    rng = np.random.default_rng(7)
    source = rng.normal(size=(30, 6))
    target = rng.normal(size=(40, 6)) + np.array([3, 0, 1, 0, 0, 0])
    direction = target.mean(axis=0) - source.mean(axis=0)
    source_fixed, target_fixed = remove_direction(source, target)
    remaining = target_fixed.mean(axis=0) - source_fixed.mean(axis=0)
    assert abs(np.dot(remaining, direction)) < 1e-10
