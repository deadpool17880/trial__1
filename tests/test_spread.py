"""Physics factors: wind, slope, moisture, weather shift."""

import numpy as np
import pytest
from conftest import make_flat

from fireline.physics.config import GRID, SpreadConfig
from fireline.physics.engine import Simulation
from fireline.physics.spotting import spot_probability
from fireline.physics.spread import edge_probability, fuel_factor, moisture_damping
from fireline.physics.weather import ShiftSchedule, Weather

CFG = SpreadConfig()
EAST, WEST = (0, 1), (0, -1)


def probability(terrain, weather: Weather, direction: tuple[int, int]) -> float:
    fuel = fuel_factor(terrain, weather, CFG)
    return float(edge_probability(terrain, weather, fuel, *direction, CFG)[32, 32])


def test_more_wind_means_faster_downwind_spread(flat) -> None:
    values = [probability(flat, Weather(v, 270.0, 45.0), EAST) for v in (0, 4, 8, 12, 16)]
    assert values == sorted(values) and len(set(values)) == 5


def test_downwind_beats_upwind(flat) -> None:
    wind = Weather(8.0, 270.0, 45.0)
    assert probability(flat, wind, EAST) > 3 * probability(flat, wind, WEST)


def test_north_wind_pushes_south(flat) -> None:
    wind = Weather(8.0, 0.0, 45.0)
    assert probability(flat, wind, (-1, 0)) > probability(flat, wind, (1, 0))


def test_ensemble_downwind_reach_grows_with_wind(flat) -> None:
    def reach(speed: float) -> float:
        total = 0
        for seed in range(10):
            schedule = ShiftSchedule(base=Weather(speed, 270.0, 45.0), shift_step=None)
            sim = Simulation(flat, [(32, 10)], seed, schedule)
            for _ in range(8):
                sim.step()
            total += np.argwhere(sim.state > 0)[:, 1].max()
        return total / 10

    assert reach(2.0) < reach(8.0) < reach(14.0)


def test_uphill_is_nonlinearly_faster() -> None:
    calm = Weather(0.0, 270.0, 45.0)

    def uphill(gradient: float) -> float:
        elevation = 1000 + np.tile(np.arange(GRID) * gradient, (GRID, 1))
        return probability(make_flat(elevation=elevation), calm, EAST)

    level, gentle, steep = uphill(0), uphill(10), uphill(20)
    assert level < gentle < steep
    assert steep - gentle > gentle - level


def test_moisture_damping_is_monotone_and_reaches_zero() -> None:
    values = moisture_damping(np.linspace(0, 0.45, 10), 0.45)
    assert (np.diff(values) <= 0).all()
    assert values[0] == 1 and values[-1] == pytest.approx(0, abs=1e-9)


def test_live_fuel_burns_slower_than_dead(flat) -> None:
    forest = make_flat(land_cover=np.full((GRID, GRID), "forest"))
    wind = Weather(5.0, 270.0, 45.0)
    assert probability(forest, wind, EAST) < probability(flat, wind, EAST)


def test_embers_rise_with_wind_and_fall_with_moisture() -> None:
    dry, wet = np.array([0.08]), np.array([0.3])
    calm, windy = Weather(6.0, 0, 40), Weather(12.0, 0, 40)
    assert spot_probability(windy, dry, CFG) > spot_probability(calm, dry, CFG)
    assert spot_probability(windy, dry, CFG) > spot_probability(windy, wet, CFG)


def test_weather_shift_is_on_by_default() -> None:
    schedule = ShiftSchedule()
    before, after = schedule.at(17), schedule.at(18)
    assert after.wind_from_deg != before.wind_from_deg
    assert after.humidity_pct < before.humidity_pct
