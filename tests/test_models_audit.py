"""Model audit: weights, probability rules, calibration bookkeeping and fallback."""

from pathlib import Path

import numpy as np
import pytest

from fireline.io.calibrate import FIT_STEPS, HELD_STEPS
from fireline.io.clean import load_terrain
from fireline.models.features import features
from fireline.models.forecast import new_spread
from fireline.models.metrics import report
from fireline.models.net import WEIGHTS, forward, load, predict, train
from fireline.physics.config import SpreadConfig
from fireline.physics.weather import Weather

CFG = SpreadConfig()


def test_weights_exist_have_the_right_shapes_and_are_finite() -> None:
    assert Path(WEIGHTS).exists()
    params = load()
    assert [p.shape for p in params] == [(14, 32), (32,), (32, 32), (32,), (32, 2), (2,)]
    assert all(np.isfinite(p).all() for p in params)


def test_missing_weights_fail_loudly() -> None:
    with pytest.raises(FileNotFoundError, match="make train"):
        load(Path("/nonexistent/weights.npz"))


def test_predictions_follow_the_probability_rules() -> None:
    rng = np.random.default_rng(0)
    x = rng.normal(size=(500, 14)).astype(np.float32)
    p30, p60 = predict(load(), x)
    assert np.isfinite(p30).all() and np.isfinite(p60).all()
    assert ((p30 >= 0) & (p60 <= 1)).all()
    assert (p60 >= p30 - 1e-12).all()


def test_features_use_only_the_current_weather() -> None:
    terrain, state = load_terrain({}), np.zeros((64, 64), dtype=int)
    state[30:33, 30:33] = 1
    now, later = Weather(8.0, 270.0, 30.0), Weather(25.0, 10.0, 10.0)
    assert np.array_equal(features(terrain, state == 1, now, CFG),
                          features(terrain, state == 1, now, CFG))
    assert not np.array_equal(features(terrain, state == 1, now, CFG),
                              features(terrain, state == 1, later, CFG))


def test_spread_has_no_nans_and_never_claims_barrier_or_burned_cells() -> None:
    terrain = load_terrain({})
    state = np.zeros((64, 64), dtype=int)
    state[20:23, 20:23] = 1
    state[40, 40] = 2
    p30, p60 = new_spread(load(), terrain, state, Weather(12.0, 260.0, 25.0), CFG)
    assert np.isfinite(p30).all() and np.isfinite(p60).all()
    assert (p30[state > 0] == 0).all() and (p60[terrain.barriers(CFG)] == 0).all()


def test_calibration_report_bookkeeping_is_consistent() -> None:
    rng = np.random.default_rng(1)
    y = (rng.random(400) < 0.3).astype(float)
    p = rng.random(400)
    out = report(y, p)
    assert out["n"] == 400
    assert out["base_rate"] == pytest.approx(y.mean())
    assert sum(row[2] for row in out["curve"]) == 400
    assert out["reliability"] >= 0 and out["resolution"] >= 0


def test_training_is_deterministic_for_a_seed() -> None:
    rng = np.random.default_rng(2)
    x = rng.normal(size=(64, 14)).astype(np.float32)
    y30 = (rng.random(64) < 0.3).astype(np.float32)
    y60 = np.maximum(y30, (rng.random(64) < 0.5)).astype(np.float32)
    first, second = train(x, y30, y60, 7, epochs=2), train(x, y30, y60, 7, epochs=2)
    for a, b in zip(first, second):
        np.testing.assert_array_equal(a, b)


def test_fit_and_held_out_steps_do_not_overlap() -> None:
    assert not set(FIT_STEPS) & set(HELD_STEPS)
    assert max(FIT_STEPS) < min(HELD_STEPS)


def test_forward_returns_two_logits() -> None:
    _, logits = forward(load(), np.zeros((5, 14), dtype=np.float32))
    assert logits.shape == (5, 2)
