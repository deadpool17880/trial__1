"""Arrival-time field and head-sector arc allocation."""

import numpy as np

from fireline.control.arrival import arrival_field, feasible_mask, travel_steps
from fireline.control.crews import load_crews
from fireline.control.planner import Planner
from fireline.io.clean import cell_index, load_terrain
from fireline.io.layers import synthetic_roads
from fireline.models.metrics import confusion, pr_auc
from fireline.models.net import load
from fireline.physics.engine import Simulation


def test_burning_cells_have_zero_arrival() -> None:
    burning = np.zeros((64, 64), dtype=bool)
    burning[5, 5] = True
    field = arrival_field(np.zeros((64, 64)), burning)
    assert field[5, 5] == 0.0
    assert field[5, 4] == 99.0


def test_higher_probability_means_earlier_arrival() -> None:
    p30 = np.full((64, 64), 0.1)
    p30[10, 10] = 0.6
    field = arrival_field(p30, np.zeros((64, 64), dtype=bool))
    assert field[10, 10] < field[20, 20]


def test_arrival_is_capped_and_finite() -> None:
    field = arrival_field(np.zeros((64, 64)), np.zeros((64, 64), dtype=bool))
    assert np.isfinite(field).all() and field.max() == 99.0


def test_travel_and_feasibility_follow_distance_and_time() -> None:
    rows, cols = np.array([0, 3]), np.array([2, 2])
    near = travel_steps((0, 0), rows, cols, speed=1.0)
    assert near[0] < near[1]
    arrival = np.array([[1.0, 10.0]])
    assert not feasible_mask(arrival, near, cut_steps=0.5)[0, 0]
    assert feasible_mask(arrival, near, cut_steps=0.5)[0, 1]


def test_arcs_stay_in_the_head_sector() -> None:
    sim = Simulation(load_terrain({}), [cell_index("C2015")], 42)
    planner = Planner(load(), synthetic_roads())
    crews = load_crews()
    radius = planner.plan_ring(sim, crews)
    planner.assign_arcs(sim, radius, crews)
    assert sum(len(arc) for arc in planner.arcs.values()) > 0
    # Wind is from 270 degrees, so the head sector is east: the offset east is
    # at least 0.83 of the offset north, because the sector half-width is 50 deg.
    for arc in planner.arcs.values():
        for row, col in arc:
            east = col - planner.origin[1]
            north = abs(row - planner.origin[0])
            assert east > 0 and north <= east / 0.83


def test_pr_auc_and_confusion_on_a_clean_split() -> None:
    y = np.array([1, 1, 0, 0])
    p = np.array([0.9, 0.8, 0.2, 0.1])
    assert pr_auc(y, p) == 1.0
    m = confusion(y, p)
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (2, 0, 0, 2)
    assert m["f1"] == 1.0
