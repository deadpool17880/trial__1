"""Minimum-cut firebreak placement."""

import numpy as np

from fireline.control.mincut import min_cut_cells
from fireline.io.clean import load_terrain, cell_index
from fireline.physics.config import SpreadConfig
from fireline.physics.engine import Simulation


def test_mincut_returns_list_of_unburned_cells() -> None:
    terrain = load_terrain({})
    sim = Simulation(terrain, [cell_index("C2015")], 42)
    cut = min_cut_cells(sim)
    assert isinstance(cut, list)
    assert all(isinstance(c, tuple) and len(c) == 2 for c in cut)
    for r, c in cut:
        assert 0 <= r < 64 and 0 <= c < 64
        assert sim.state[r, c] == 0  # unburned
        assert not terrain.barriers(SpreadConfig())[r, c]


def test_mincut_size_grows_with_fire() -> None:
    terrain = load_terrain({})
    sim = Simulation(terrain, [cell_index("C2015")], 42)
    first = len(min_cut_cells(sim))
    for _ in range(3):
        sim.step()
    later = len(min_cut_cells(sim))
    assert later >= first
