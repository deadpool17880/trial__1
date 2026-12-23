"""Physics audit: barriers, burnout, embers, water and numeric health over seeds."""

import numpy as np
import pytest
from conftest import make_flat

from fireline.physics.config import GRID
from fireline.physics.engine import BURNED, BURNING, UNBURNED, Simulation
from fireline.physics.weather import ShiftSchedule, Weather
from fireline.scenario import synthetic_terrain

WINDY = ShiftSchedule(Weather(14.0, 270.0, 20.0), shift_step=None)
CALM = ShiftSchedule(Weather(0.0, 270.0, 45.0), shift_step=None)


@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4])
def test_no_nans_and_no_burning_on_barriers(seed: int) -> None:
    sim = Simulation(synthetic_terrain(seed), [(32, 20)], seed)
    for _ in range(36):
        sim.step()
        for grid in (sim.state, sim.age, sim.wet):
            assert np.isfinite(grid).all()
        assert not (sim.state[sim.barrier] == BURNING).any()
        assert not (sim.state[sim.barrier] == BURNED).any()
        assert sum(sim.counts().values()) == GRID * GRID


def test_every_burned_cell_was_burning_first(flat) -> None:
    sim = Simulation(flat, [(32, 32)], 9)
    ever_burning = sim.state == BURNING
    for _ in range(20):
        before = sim.state == BURNED
        sim.step()
        ever_burning |= sim.state == BURNING
        newly_burned = (sim.state == BURNED) & ~before
        assert not (newly_burned & ~ever_burning).any(), "a cell burned without burning first"


def test_ignition_burns_out_after_the_configured_duration(flat) -> None:
    sim = Simulation(flat, [(32, 32)], 4, CALM)
    heavy = flat.fuel_density[32, 32] >= sim.config.heavy_fuel_density
    expected = sim.config.heavy_burn_steps if heavy else sim.config.burn_steps
    for _ in range(expected):
        sim.step()
    assert sim.state[32, 32] == BURNED, "the ignition cell never burned out"
    assert sim.age[32, 32] == expected, "burnout came at the wrong step"


def test_embers_are_logged_downwind_and_on_receptive_ground() -> None:
    sim = Simulation(make_flat(), [(32, 5)], 3, WINDY)
    for _ in range(24):
        sim.step()
    assert sim.spot_log
    for spot in sim.spot_log:
        d_row = spot.target[0] - spot.source[0]
        d_col = spot.target[1] - spot.source[1]
        assert d_col > 0
        assert max(abs(d_row), abs(d_col)) <= sim.config.spot_max_cells
        assert not sim.barrier[spot.target]
        assert not sim.line[spot.target]


def test_no_embers_on_calm_days(flat) -> None:
    sim = Simulation(flat, [(32, 32)], 3, CALM)
    for _ in range(24):
        sim.step()
    assert not sim.spot_log


def test_wet_ground_never_ignites_and_dries_out(flat) -> None:
    sim = Simulation(flat, [(32, 20)], 5, WINDY)
    wet = np.zeros((GRID, GRID), dtype=bool)
    wet[28:37, 26:31] = True
    assert sim.drop_water(wet, 3) > 0
    for _ in range(3):
        sim.step()
        assert not (sim.state[wet] == BURNING).any()
    assert (sim.wet[wet] == 0).all()


def test_control_line_never_lands_on_burning_or_barrier_cells(flat) -> None:
    sim = Simulation(flat, [(32, 32)], 2)
    sim.step()  # the ignition cell is now burning
    sim.barrier[20, 20] = True
    cells = np.zeros((GRID, GRID), dtype=bool)
    cells[32, 32] = True
    cells[20, 20] = True
    assert sim.build_line(cells) == 0
    assert sim.line.sum() == 0


def test_no_unburned_cell_is_skipped_by_the_state_machine(flat) -> None:
    sim = Simulation(flat, [(32, 32)], 6, WINDY)
    for _ in range(24):
        before = sim.state.copy()
        sim.step()
        assert set(np.unique(sim.state)) <= {UNBURNED, BURNING, BURNED}
        assert not ((before != UNBURNED) & (sim.state == UNBURNED)).any()
