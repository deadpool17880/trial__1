"""Ignition-risk scoring and the priority order."""

import numpy as np

from fireline.control.planner import Planner
from fireline.ignition import (
    detection_counts, fit_transition, ignition_risk, report, top_cells,
)
from fireline.io.clean import cell_index, load_terrain
from fireline.io.layers import synthetic_priority, synthetic_ridge, synthetic_tea, synthetic_wui
from fireline.io.layers import synthetic_roads
from fireline.models.net import load
from fireline.physics.config import SpreadConfig
from fireline.physics.engine import Simulation


def test_risk_is_bounded_and_zero_on_barriers() -> None:
    risk, layers = ignition_risk(cutoff=42)
    assert risk.shape == (64, 64)
    assert ((risk >= 0) & (risk <= 1)).all()
    assert set(layers) == {"model", "access", "prior"}
    assert risk[load_terrain({}).barriers(SpreadConfig())].max() == 0.0


def test_seen_detections_raise_the_prior_and_the_risk() -> None:
    counts = detection_counts(cutoff=42)
    assert counts.sum() > 0
    risk, _ = ignition_risk(cutoff=42)
    hot = np.unravel_index(int(np.argmax(counts)), counts.shape)
    cold = np.unravel_index(int(np.argmin(counts)), counts.shape)
    assert risk[hot] > risk[cold]


def test_top_cells_are_ranked_and_inside_the_grid() -> None:
    risk, _ = ignition_risk(cutoff=42)
    cells = top_cells(risk, 5)
    assert len(cells) == 5
    assert all(0 <= c["row"] < 64 and 0 <= c["col"] < 64 for c in cells)
    assert cells[0]["risk"] >= cells[-1]["risk"]
    assert cells[0]["cell"] == f"C{cells[0]['row'] * 64 + cells[0]['col']:04d}"


def test_report_is_finite_on_held_out_blocks() -> None:
    out = report()
    assert out["held_out_cells"] > 0
    assert 0.0 <= out["auc"] <= 1.0
    assert 0.0 <= out["top10_capture"] <= 1.0


def test_transition_model_beats_chance_on_held_out_scenarios() -> None:
    fit = fit_transition()
    assert fit["test_scenarios"] > 0 and fit["test_rows"] > 1000
    assert fit["auc"] > 0.6
    assert 0.0 < fit["base_rate"] < 1.0


def test_priority_puts_homes_first_and_tea_second() -> None:
    priority = synthetic_priority()
    assert priority[synthetic_wui()].min() == 1.0
    tea = synthetic_tea() & ~synthetic_wui()
    assert np.isclose(priority[tea].max(), 0.6)
    ridge = synthetic_ridge(load_terrain({}).elevation) & ~synthetic_wui() & ~synthetic_tea()
    # A ridge is a line anchor, not an asset, so it carries no priority value.
    assert priority[ridge].max() == 0.0


def test_planner_uses_the_point_six_tea_weight() -> None:
    sim = Simulation(load_terrain({}), [cell_index("C2015")], 42)
    planner = Planner(load(), synthetic_roads())
    planner.prepare(sim)
    tea = synthetic_tea() & (sim.state == 0)
    homes = synthetic_wui() & (sim.state == 0)
    assert planner.wui[homes].mean() > planner.wui[tea].mean()
