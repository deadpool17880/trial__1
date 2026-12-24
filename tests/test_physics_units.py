"""Unit tests for individual physical calculations."""

import math

import numpy as np
import pytest

from fireline.physics.config import SpreadConfig
from fireline.physics.spread import (
    downwind_unit, moisture_damping, slope_factor, wind_factor,
)
from fireline.physics.terrain import Terrain
from fireline.physics.weather import Weather


CFG = SpreadConfig()


def test_downwind_unit_is_unit_length() -> None:
    for deg in (0.0, 45.0, 90.0, 270.0):
        n, e = downwind_unit(deg)
        assert math.isclose(math.hypot(n, e), 1.0, abs_tol=1e-9)


def test_moisture_damping_zero_at_extinction() -> None:
    m = np.array([[CFG.moisture_extinction]])
    assert moisture_damping(m, CFG.moisture_extinction)[0, 0] == pytest.approx(0.0, abs=1e-9)


def test_moisture_damping_one_at_zero_moisture() -> None:
    m = np.array([[0.0]])
    assert moisture_damping(m, CFG.moisture_extinction)[0, 0] == pytest.approx(1.0)


def test_wind_factor_downwind_greater_than_upwind() -> None:
    w = Weather(8.0, 270.0, 45.0)
    down = wind_factor(w, 0, 1, CFG)
    up = wind_factor(w, 0, -1, CFG)
    assert down > up


def test_slope_factor_uphill_greater_than_flat() -> None:
    rise = np.array([[50.0]])
    flat = np.array([[0.0]])
    assert slope_factor(rise, 100.0, CFG)[0, 0] > slope_factor(flat, 100.0, CFG)[0, 0]
