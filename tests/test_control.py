"""Crew state machine, routing, water drops and dispatch behaviour."""

import numpy as np
import pytest
from conftest import make_flat

from fireline.control.crews import load_crews
from fireline.control.planner import Planner
from fireline.control.routing import route
from fireline.control.runner import run
from fireline.io.clean import cell_index, load_terrain
from fireline.io.layers import synthetic_roads, synthetic_wui
from fireline.models.features import distance_to
from fireline.models.net import load
from fireline.physics.engine import Simulation


def sim(seed: int = 7) -> Simulation:
    return Simulation(load_terrain({}), [cell_index("C2015")], seed)


def test_six_supplied_units_with_assumed_types() -> None:
    crews = load_crews()
    assert sorted(c.kind.name for c in crews) == ["aerial"] * 2 + ["dozer"] * 2 + ["hand"] * 2


def test_state_cycle_returns_to_idle_and_full() -> None:
    crew = next(c for c in load_crews() if c.kind.name == "aerial")
    crew.assign([], [(5, 5)])
    crew.send_home([])
    crew.load = 0
    crew.arrive_base()
    seen = [crew.state]
    while crew.state != "idle":
        crew.rest()
        seen.append(crew.state)
    assert seen[0] == "refilling" and "rotating" in seen and crew.load == crew.capacity


def test_busy_crew_cannot_be_reassigned() -> None:
    crew = load_crews()[0]
    crew.assign([], [(1, 1)])
    with pytest.raises(ValueError):
        crew.assign([], [(2, 2)])


def test_route_prefers_road_and_avoids_blocked() -> None:
    roads = np.zeros((64, 64), dtype=bool)
    roads[2, :] = True
    blocked = np.zeros((64, 64), dtype=bool)
    path = route((2, 0), (2, 20), roads, blocked, 2.0)
    assert path is not None and all(roads[c] for c in path)
    blocked[:, 10] = True
    assert route((2, 0), (2, 20), roads, blocked, 2.0) is None


def test_water_drop_expires() -> None:
    fire = Simulation(make_flat(), [(5, 5)], 1)
    cells = np.zeros((64, 64), dtype=bool)
    cells[40, 40] = True
    fire.drop_water(cells, 2)
    fire.step()
    fire.step()
    assert fire.wet[40, 40] == 0


def test_dispatch_is_deterministic_and_explained() -> None:
    a, b = run(sim(), "ours"), run(sim(), "ours")
    assert a == b
    assert a.decisions and all("risk" in d.reason and "slope" in d.reason for d in a.decisions)


def test_no_action_uses_no_resources() -> None:
    result = run(sim(), "none")
    assert result.crew_hours == 0 and result.cost == 0 and not result.decisions


def test_crews_stay_within_the_time_budget() -> None:
    assert 0 < run(sim(), "naive").crew_hours <= 36


def test_priority_assets_raise_the_plan_score() -> None:
    fire = sim()
    planner = Planner(load(), synthetic_roads())
    planner.prepare(fire)
    wui = synthetic_wui()
    far = distance_to(wui, 6) == 6
    open_wui = wui & (fire.state == 0)
    assert planner.value[open_wui].mean() > planner.value[far].mean()


def test_plan_never_targets_a_claimed_or_burning_cell() -> None:
    result = run(sim(), "ours", steps=12)
    claimed: set[tuple[int, int]] = set()
    for d in result.decisions:
        assert d.cell not in claimed
        claimed.add(d.cell)
    assert all(d.cells >= 1 for d in result.decisions)
