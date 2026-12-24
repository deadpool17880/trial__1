"""Resource sheet, travel pricing, deconfliction, refills and priority protection."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import make_flat

from fireline.control.crews import load_crews, resource_frame, validate_resources
from fireline.control.routing import ghat_cost
from fireline.control.runner import advance, ghat_factor, run
from fireline.io.clean import cell_index
from fireline.io.layers import synthetic_roads
from fireline.physics.engine import Simulation

SHEET = Path("data/raw/core_reference/resources.csv")


def sim(seed: int = 7) -> Simulation:
    return Simulation(make_flat(), [(32, 20)], seed)


def test_sheet_is_complete_and_in_range() -> None:
    frame = resource_frame()
    assert len(frame) == 6
    assert frame.unit_id.is_unique
    assert frame.road_speed_m_per_min.ge(frame.offroad_speed_m_per_min).all()
    roads = synthetic_roads()
    for row in frame.itertuples():
        assert roads[cell_index(row.hub_cell)], f"{row.unit_id} hub is not on a road"


def test_crews_get_hub_and_speeds_from_the_sheet() -> None:
    crews = load_crews()
    assert all(c.hub != c.base for c in crews)
    assert all(c.offroad_speed_m_per_min <= c.road_speed_m_per_min for c in crews)


@pytest.mark.parametrize(
    "column,value",
    [("road_speed_m_per_min", 0), ("offroad_speed_m_per_min", 500),
     ("capacity_cells", 0), ("cooldown_min", 999), ("refill_min", 999)],
)
def test_bad_numbers_are_rejected(column: str, value: float) -> None:
    frame = pd.read_csv(SHEET)
    frame.loc[0, column] = value
    with pytest.raises(ValueError):
        validate_resources(frame)


def test_off_grid_and_duplicate_units_are_rejected() -> None:
    frame = pd.read_csv(SHEET)
    frame.loc[0, "hub_cell"] = "C9999"
    with pytest.raises(ValueError):
        validate_resources(frame)
    frame = pd.read_csv(SHEET)
    frame.loc[1, "unit_id"] = frame.loc[0, "unit_id"]
    with pytest.raises(ValueError):
        validate_resources(frame)


def test_ghat_uphill_costs_more_than_downhill() -> None:
    elevation = np.zeros((64, 64))
    elevation[33, 20] = 300.0
    assert ghat_cost((32, 20), (33, 20), elevation) > 1.0
    assert ghat_cost((33, 20), (32, 20), elevation) == 1.0
    assert ghat_cost((32, 20), (33, 20), None) == 1.0
    flat = Simulation(make_flat(), [(32, 20)], 1)
    assert ghat_factor(flat, (32, 20), (33, 20)) == 1.0


def test_crews_do_not_share_a_cell_in_one_step() -> None:
    result = run(sim(), "ours", steps=10)
    seen: set[tuple[int, tuple[int, int]]] = set()
    for d in result.decisions:
        key = (d.step, d.cell)
        assert key not in seen, f"two crews sent to {d.cell} at step {d.step}"
        seen.add(key)


def test_aerial_hub_refill_loop_is_used() -> None:
    # The head-sector plan gives each unit fewer cells per task, so a full shift
    # is needed before a crew uses a whole load and refills.
    result = run(sim(), "ours", steps=36)
    assert result.refills > 0
    assert result.travel_m > 0 and result.line_m >= 0


def test_a_cutting_crew_uses_up_its_finite_load() -> None:
    """No infinite suppression: every cell of line costs one unit of load."""
    flat = make_flat()
    crew = load_crews()[1]  # a hand crew, one cell per step
    task = [(32, 20 + k) for k in range(1, 4)]
    crew.assign([], task)
    crew.state = "cutting"
    before = crew.load
    for _ in range(3):
        advance(Simulation(flat, [(32, 5)], 1), crew, synthetic_roads())
    assert crew.load == before - 3
    assert crew.load >= 0


def test_priority_mask_is_measured() -> None:
    mask = np.ones((64, 64), dtype=bool)
    result = run(sim(), "none", steps=3, priority_mask=mask)
    assert result.priority_cells == 64 * 64
    assert result.priority_burned == int(result.burned_ha)


def test_crew_send_home_goes_to_the_given_hub() -> None:
    crew = load_crews()[0]
    crew.assign([], [(1, 1)])
    crew.send_home([(5, 5)])
    assert crew.state == "returning" and crew.task == []
