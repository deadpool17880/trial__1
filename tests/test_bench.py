"""Benchmark statistics and budget."""

from fireline.bench import canyon_cell, paired
from fireline.control.runner import run
from fireline.io.clean import cell_index, load_terrain
from fireline.physics.config import SpreadConfig
from fireline.physics.engine import Simulation


def test_paired_test_detects_a_consistent_gap_only() -> None:
    same = paired([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], 1)
    gap = paired([10.0] * 20, [20.0] * 20, 1)
    assert same["p_value"] == 1.0 and gap["p_value"] < 0.001 and gap["mean_diff_ha"] == -10


def test_canyon_ignition_is_burnable() -> None:
    terrain = load_terrain({})
    assert not terrain.barriers(SpreadConfig())[canyon_cell(terrain)]


def test_smaller_budget_uses_fewer_hours() -> None:
    def hours(budget: float) -> float:
        fire = Simulation(load_terrain({}), [cell_index("C2015")], 3)
        return run(fire, "naive", budget_hours=budget).crew_hours

    assert hours(6.0) <= 7.0 < hours(36.0)
