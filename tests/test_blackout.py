"""Blackout: arrival lag, no peeking, probability rules, scoring and determinism."""

import numpy as np
import pytest

from fireline.blackout.ensemble import NEVER, Ensemble
from fireline.blackout.filter import ParticleFilter
from fireline.blackout.run import evaluate
from fireline.blackout.packets import Feed, sensor_model, supplied_feed
from fireline.blackout.score import apply_logistic, average_precision, fit_logistic
from fireline.io.clean import cell_index, load_terrain
from fireline.physics.engine import Simulation
from fireline.physics.weather import ShiftSchedule, Weather

IGNITION = cell_index("C2015")


@pytest.fixture(scope="module")
def feed() -> Feed:
    return supplied_feed("BLIND01", min_lag_steps=3)


@pytest.fixture(scope="module")
def likelihood() -> np.ndarray:
    return sensor_model()[0]


def forecast_at(feed: Feed, likelihood: np.ndarray, step: int, seed: int = 5):
    particles = ParticleFilter(load_terrain({}), IGNITION, feed, likelihood, 0.1, seed, 32)
    for _ in range(step):
        particles.update()
    return particles.forecast()


def test_minimum_lag_is_applied_to_every_packet(feed: Feed) -> None:
    assert (feed.thermal.available_step - feed.thermal.event_step).min() == 3
    assert (feed.weather.available_step - feed.weather.event_step).min() == 3


def test_nothing_is_visible_before_it_arrives(feed: Feed) -> None:
    assert feed.seen(10).available_step.max() <= 10
    assert feed.seen(10).event_step.max() <= 7
    assert set(feed.arrived(10).available_step) == {10}


def test_future_packets_cannot_change_the_present(feed: Feed, likelihood: np.ndarray) -> None:
    thermal, weather = feed.thermal.copy(), feed.weather.copy()
    thermal.loc[thermal.available_step > 12, "value"] = 1.0
    weather.loc[weather.available_step > 12, "wind_ms"] = 30.0
    poisoned = Feed(thermal, weather, "BLIND01", 3)
    for a, b in zip(forecast_at(feed, likelihood, 12), forecast_at(poisoned, likelihood, 12)):
        np.testing.assert_array_equal(a, b)


def test_probabilities_are_bounded_and_grow_with_time(
    feed: Feed, likelihood: np.ndarray
) -> None:
    p30, p60 = forecast_at(feed, likelihood, 9)
    assert p30.min() >= 0 and p60.max() <= 1 + 1e-9 and (p60 >= p30 - 1e-12).all()
    assert p60.sum() > p30.sum() > 0


def test_same_seed_is_bit_identical(feed: Feed, likelihood: np.ndarray) -> None:
    first, second = (forecast_at(feed, likelihood, 9) for _ in range(2))
    np.testing.assert_array_equal(first[1], second[1])


def test_ensemble_never_burns_barriers() -> None:
    fires = Ensemble(load_terrain({}), IGNITION, 16, np.random.default_rng(1))
    for step in range(30):
        fires.advance(fires.arrival, step, Weather(10.0, 270.0, 25.0))
    assert (fires.arrival[:, fires.barrier] == NEVER).all()


def test_ensemble_matches_the_engine_on_average() -> None:
    terrain, calm = load_terrain({}), ShiftSchedule(shift_step=None)
    fires = Ensemble(terrain, IGNITION, 64, np.random.default_rng(2))
    fires.speed[:] = 1.0
    for step in range(20):
        fires.advance(fires.arrival, step, calm.base)
    areas = []
    for seed in range(64):
        sim = Simulation(terrain, [IGNITION], seed, calm)
        for _ in range(20):
            sim.step()
        areas.append(sim.affected_ha())
    ensemble_area = (fires.arrival < NEVER).sum((1, 2)).mean()
    assert ensemble_area == pytest.approx(np.mean(areas), rel=0.1)


def test_average_precision_on_a_known_ranking() -> None:
    y = np.array([1.0, 0.0, 1.0, 0.0])
    assert average_precision(y, np.array([0.9, 0.8, 0.7, 0.1])) == pytest.approx(5 / 6)
    assert average_precision(y, np.zeros(4)) == pytest.approx(0.5)


def test_evaluate_adds_a_brier_interval_that_brackets_the_score() -> None:
    rng = np.random.default_rng(4)
    shape = (64, 64)
    burnable = np.ones(shape, dtype=bool)
    truth = {54: {"burnable": burnable,
                  "new_affected_3": (rng.random(shape) < 0.3).astype(float),
                  "new_affected_6": (rng.random(shape) < 0.4).astype(float)}}
    p = rng.random(shape)
    grids = np.zeros((72, 2, *shape))
    grids[:, 0] = grids[:, 1] = p
    out = evaluate({"ours": grids}, truth, (54,))
    for horizon in ("30min", "60min"):
        row = out[horizon]["ours"]
        low, high = row["brier_ci95"]
        assert 0 <= low <= row["brier"] <= high <= 1


def test_logistic_calibration_recovers_the_base_rate() -> None:
    y = np.array([1.0] * 2 + [0.0] * 8)
    x = np.zeros((10, 1))
    np.testing.assert_allclose(apply_logistic(fit_logistic(x, y), x), 0.2, atol=1e-3)
