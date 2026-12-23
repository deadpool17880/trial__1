"""Model outputs behave like probabilities and beat the trivial reference."""

import numpy as np

from fireline.io.clean import load_terrain
from fireline.models.cal01 import evaluate_cal01
from fireline.models.forecast import new_spread
from fireline.models.net import load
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
