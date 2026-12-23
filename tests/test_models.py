"""Model outputs behave like probabilities and beat the trivial reference."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from fireline.io.clean import load_terrain
from fireline.models.cal01 import evaluate_cal01
from fireline.models.forecast import new_spread
from fireline.models.metrics import ece, paired_intervals, report
from fireline.models.net import load, predict
from fireline.physics.config import SpreadConfig
from fireline.physics.weather import Weather

CFG = SpreadConfig()


def forecast(wind_from: float = 270.0) -> tuple[np.ndarray, ...]:
    state = np.zeros((64, 64), dtype=int)
    state[30:33, 30:33] = 1
    return (state, *new_spread(load(), load_terrain({}), state, Weather(9.0, wind_from, 30), CFG))


def test_probabilities_are_bounded_and_monotone_in_time() -> None:
    _, p30, p60 = forecast()
    assert ((p30 >= 0) & (p60 <= 1)).all()
    assert (p60 >= p30 - 1e-12).all()


def test_affected_and_barrier_cells_have_no_new_spread() -> None:
    state, _, p60 = forecast()
    assert (p60[state > 0] == 0).all()
    assert (p60[load_terrain({}).barriers(CFG)] == 0).all()


def test_risk_follows_the_wind() -> None:
    _, _, west_wind = forecast(270.0)
    _, _, east_wind = forecast(90.0)
    assert west_wind[31, 36] > east_wind[31, 36]


def test_model_beats_distance_ranking_on_cal01() -> None:
    result = evaluate_cal01()
    assert result["60min"]["auc"] > result["distance_only_auc"][1]


def test_extreme_inputs_stay_finite_and_bounded() -> None:
    x = np.array([[1e12, -1e12, np.inf, -np.inf, np.nan, 0.0] * 2 + [1e9, -1e9]], dtype=float)
    p30, p60 = predict(load(), x)
    assert np.isfinite(p30).all() and np.isfinite(p60).all()
    assert ((p30 >= 0) & (p60 <= 1)).all() and (p60 >= p30 - 1e-12).all()
    assert all(np.isfinite(p).all() for p in load())


def test_extreme_weather_and_relief_never_produce_nans() -> None:
    terrain = load_terrain({})
    steep = replace(terrain, elevation=terrain.elevation * 1.8 + 500)
    state = np.zeros((64, 64), dtype=int)
    state[30:33, 30:33] = 1
    for weather in (Weather(80.0, 0.0, 0.0), Weather(0.0, 359.0, 100.0), Weather(40.0, 180.0, -30.0)):
        p30, p60 = new_spread(load(), steep, state, weather, CFG)
        assert np.isfinite(p30).all() and np.isfinite(p60).all()
        assert p30.min() >= 0 and p60.max() <= 1


def test_ece_is_zero_for_a_perfect_forecast_and_inside_the_unit_interval() -> None:
    y = np.array([1.0, 0.0, 1.0, 0.0])
    assert ece(y, y) == pytest.approx(0.0)
    assert 0.0 <= ece(y, np.full(4, 0.5)) <= 1.0
    assert "ece" in report(y, np.full(4, 0.5))


def test_model_code_never_reads_the_supplied_transitions() -> None:
    root = Path("fireline/models")
    offenders = [p.name for p in root.glob("*.py")
                 if "historical_transitions" in p.read_text()]
    assert not offenders, f"model code reads the leak-prone table: {offenders}"


def test_intervals_bracket_the_point_estimate_and_repeat() -> None:
    rng = np.random.default_rng(0)
    y = (rng.random(400) < 0.3).astype(float)
    p = np.clip(0.3 * y + rng.random(400) * 0.6, 0.0, 1.0)
    q = np.full(400, 0.3)
    ci = paired_intervals(y, p, q, seed=0)
    low, high = ci["auc_ci95"]
    assert low <= report(y, p)["auc"] <= high
    low_brier, high_brier = ci["brier_gain_ci95"]
    assert low_brier < high_brier
    assert ci == paired_intervals(y, p, q, seed=0)


def test_model_report_carries_positive_auc_gain_intervals() -> None:
    result = json.loads(Path("data/model_report.json").read_text())
    for name in ("strong_wind", "very_dry", "steep"):
        block = result["regimes"][name]
        ci = block["ci95_60min"]
        low, high = ci["auc_gain_ci95"]
        assert 0 < low <= high
        assert ci["auc_ci95"][0] <= block["60min"]["auc"] <= ci["auc_ci95"][1]
        assert ci["draws"] > 0


def test_model_report_lists_held_out_regimes_with_real_counts() -> None:
    result = json.loads(Path("data/model_report.json").read_text())
    assert set(result["regimes"]) == {"train", "strong_wind", "very_dry", "steep"}
    for block in result["regimes"].values():
        for key in ("30min", "60min", "distance_only_30min", "distance_only_60min"):
            assert block[key]["n"] > 0
            assert 0 <= block[key]["brier"] <= 1 and 0 <= block[key]["auc"] <= 1
