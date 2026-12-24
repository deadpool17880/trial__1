"""Containment feasibility estimates and the ring verdict in a run."""

import numpy as np
import pytest

from fireline.control.feasibility import (
    arrival_steps, assess, choose_radius, crew_rate, line_budget, perimeter_cells,
)
from fireline.control.crews import load_crews
from fireline.control.runner import run
from fireline.containment import first_contained, spread_rate
from fireline.io.clean import cell_index, load_terrain
from fireline.physics.engine import Simulation
from fireline.physics.config import SpreadConfig
from fireline.physics.weather import ShiftSchedule


def test_perimeter_grows_by_eight_cells_per_ring() -> None:
    assert [perimeter_cells(r) for r in (5, 8, 12)] == [40, 64, 96]


def test_travel_slows_every_crew() -> None:
    crews = load_crews()
    assert all(crew_rate(c, 0.0) > crew_rate(c, 8.0) for c in crews)


def test_line_budget_falls_with_travel() -> None:
    crews = load_crews()
    assert line_budget(crews, 36, 0.0) > line_budget(crews, 36, 6.0) > 0


def test_fast_fire_makes_the_ring_infeasible() -> None:
    crews = load_crews()
    assert not assess(5, crews, 0.6, 36, 2.0).feasible
    assert assess(5, crews, 0.6, 36, 2.0).slack_steps < 0


def test_slow_fire_makes_the_ring_feasible() -> None:
    verdict = assess(5, load_crews(), 0.05, 36, 2.0)
    assert verdict.feasible and verdict.slack_steps > 0


def test_choose_radius_returns_the_smallest_feasible_ring() -> None:
    verdict = choose_radius(load_crews(), 0.01, 36, 1.0)
    assert verdict.feasible and verdict.radius == 5


def test_choose_radius_reports_the_best_slack_when_none_fits() -> None:
    verdict = choose_radius(load_crews(), 5.0, 36, 2.0)
    assert not verdict.feasible
    assert "fire arrives" in verdict.reason or "cells" in verdict.reason


def test_arrival_is_monotonic_in_radius() -> None:
    assert arrival_steps(4, 0.5) < arrival_steps(8, 0.5)


def test_benchmark_fire_is_recorded_as_infeasible() -> None:
    terrain, ignition, schedule = load_terrain({}), cell_index("C2015"), ShiftSchedule()
    result = run(Simulation(terrain, [ignition], 42, schedule), "ours")
    assert result.feasibility is not None
    assert not result.feasibility["feasible"]
    assert result.feasibility["slack_steps"] < 0
    assert any("fire arrives" in d.reason or "cells" in d.reason for d in result.decisions)


def test_slower_fire_spreads_less() -> None:
    terrain, ignition = load_terrain({}), cell_index("C2015")
    assert spread_rate(terrain, ignition, 42, 0.15) < spread_rate(terrain, ignition, 42, 0.8)


def test_no_containment_credit_from_a_fire_that_dies_out() -> None:
    fake = {"rates": {"0.10": {"strategies": {"ours": {
        "contained_runs": 10, "line_m": 0.0}}}}}
    assert first_contained(fake) is None
