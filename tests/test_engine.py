"""Engine behaviour: conservation, barriers, determinism, spotting."""

import numpy as np
import pytest
from conftest import make_flat

from fireline.physics.config import GRID
from fireline.physics.engine import BURNING, UNBURNED, Simulation
from fireline.physics.weather import ShiftSchedule, Weather
from fireline.scenario import synthetic_terrain

CALM = ShiftSchedule(base=Weather(0.0, 270.0, 45.0), shift_step=None)


def run(sim: Simulation, steps: int) -> Simulation:
    for _ in range(steps):
        sim.step()
    return sim


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_cells_conserved_every_step(seed: int) -> None:
    sim = Simulation(synthetic_terrain(seed), [(32, 20)], seed)
    for _ in range(36):
        sim.step()
        assert sum(sim.counts().values()) == GRID * GRID


def test_unburned_never_increases(flat) -> None:
    sim = Simulation(flat, [(32, 32)], 4)
    last = sim.counts()["unburned"]
    for _ in range(20):
        sim.step()
        assert sim.counts()["unburned"] <= last
        last = sim.counts()["unburned"]


def test_water_rock_and_empty_fuel_never_burn() -> None:
    water = np.zeros((GRID, GRID), dtype=bool)
    water[:, 36] = True
    cover = np.full((GRID, GRID), "grass")
    cover[10, :] = "rock"
    density = np.full((GRID, GRID), 0.7)
    density[50, :] = 0.0
    terrain = make_flat(water=water, land_cover=cover, fuel_density=density)
    sim = run(Simulation(terrain, [(32, 32)], 5), 36)
    solid = water | (cover == "rock") | (density == 0)
    assert (sim.state[solid] == UNBURNED).all()


def test_extreme_slope_is_a_barrier() -> None:
    elevation = np.full((GRID, GRID), 1000.0)
    elevation[:, 40:] += 500.0
    sim = Simulation(make_flat(elevation=elevation), [(32, 20)], 1)
    assert sim.barrier[:, 39:41].all()


def test_control_line_holds_without_embers(flat) -> None:
    sim = Simulation(flat, [(32, 20)], 6, CALM)
    wall = np.zeros((GRID, GRID), dtype=bool)
    wall[:, 24] = True
    assert sim.build_line(wall) == GRID
    run(sim, 72)
    assert (sim.state[:, 24:] == UNBURNED).all()


def test_diagonal_cannot_leak_between_line_corners(flat) -> None:
    sim = Simulation(flat, [(10, 10)], 7, CALM)
    rows, cols = np.mgrid[0:GRID, 0:GRID]
    assert sim.build_line(rows + cols == 22) == 23
    run(sim, 72)
    assert (sim.state[rows + cols > 22] == UNBURNED).all()
    assert sim.affected_ha() > 50


def test_line_cannot_be_built_on_fire(flat) -> None:
    sim = Simulation(flat, [(32, 32)], 1)
    cells = np.zeros((GRID, GRID), dtype=bool)
    cells[32, 32] = True
    assert sim.build_line(cells) == 0
    assert sim.state[32, 32] == BURNING


def test_same_seed_is_bit_identical() -> None:
    a = run(Simulation(synthetic_terrain(8), [(32, 20)], 8), 36)
    b = run(Simulation(synthetic_terrain(8), [(32, 20)], 8), 36)
    assert np.array_equal(a.state, b.state)
    assert a.spot_log == b.spot_log


def test_different_seeds_differ(flat) -> None:
    a = run(Simulation(flat, [(32, 32)], 1), 12)
    b = run(Simulation(flat, [(32, 32)], 2), 12)
    assert not np.array_equal(a.state, b.state)


def test_spot_fires_are_logged_downwind_within_range(flat) -> None:
    windy = ShiftSchedule(base=Weather(14.0, 270.0, 20.0), shift_step=None)
    sim = run(Simulation(flat, [(32, 5)], 3, windy), 24)
    assert sim.spot_log
    for spot in sim.spot_log:
        d_row = spot.target[0] - spot.source[0]
        d_col = spot.target[1] - spot.source[1]
        assert d_col > 0
        assert max(abs(d_row), abs(d_col)) <= sim.config.spot_max_cells


def test_ignition_on_barrier_is_rejected() -> None:
    water = np.zeros((GRID, GRID), dtype=bool)
    water[5, 5] = True
    with pytest.raises(ValueError):
        Simulation(make_flat(water=water), [(5, 5)], 1)


def test_burned_cells_never_return_to_burning(flat) -> None:
    sim = Simulation(flat, [(32, 32)], 5)
    for _ in range(36):
        burned = sim.state == 2
        sim.step()
        assert (sim.state[burned] == 2).all(), "a burned cell was re-ignited"


def test_spot_probability_is_a_probability_in_extreme_weather(flat) -> None:
    from fireline.physics.spotting import spot_probability

    dry = np.zeros((GRID, GRID))
    wet = np.full((GRID, GRID), 0.9)
    for weather in (Weather(0.0, 0.0, 0.0), Weather(120.0, 359.0, 100.0)):
        for moisture in (dry, wet):
            p = spot_probability(weather, moisture, sim_config())
            assert np.isfinite(p).all() and (p >= 0).all() and (p <= 1).all()


def test_random_draws_do_not_leak_between_two_simulations(flat) -> None:
    a = Simulation(flat, [(32, 20)], 11)
    b = Simulation(flat, [(10, 10)], 12)
    for _ in range(20):
        a.step()
        b.step()
    solo_a = run(Simulation(flat, [(32, 20)], 11), 20)
    solo_b = run(Simulation(flat, [(10, 10)], 12), 20)
    assert np.array_equal(a.state, solo_a.state)
    assert np.array_equal(b.state, solo_b.state)


def sim_config():
    from fireline.physics.config import SpreadConfig

    return SpreadConfig()


def test_default_fire_does_not_fizzle() -> None:
    """Guard: a benchmark is meaningless if the uncontrolled fire dies on its own."""
    sizes = [
        run(Simulation(synthetic_terrain(s), [(32, 20)], s), 36).affected_ha() for s in range(10)
    ]
    assert min(sizes) > 100
