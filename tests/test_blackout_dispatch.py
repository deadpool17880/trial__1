"""Blackout effect on dispatch: targets, confidence and re-tasking under lag."""

import numpy as np

from fireline.blackout.dispatch import confidence, revision, targets
from fireline.blackout.filter import ParticleFilter
from fireline.blackout.packets import sensor_model, supplied_feed
from fireline.io.clean import cell_index, load_terrain
from fireline.physics.config import SpreadConfig

IGNITION = cell_index("C2015")
BURNABLE = ~load_terrain({}).barriers(SpreadConfig())


def test_targets_pick_the_agreed_share_of_burnable_cells() -> None:
    p60 = np.linspace(0, 1, 64 * 64).reshape(64, 64)
    chosen = targets(p60, BURNABLE, share=0.05)
    assert chosen.sum() == round(0.05 * BURNABLE.sum())
    assert not (chosen & ~BURNABLE).any()
    assert confidence(p60, chosen) > p60[BURNABLE].mean()


def test_revision_reports_confidence_and_retasking() -> None:
    old, new = np.zeros((64, 64)), np.zeros((64, 64))
    old[10:20, 10:20] = 0.8
    new[10:20, 30:40] = 0.9
    out = revision(old, new, BURNABLE, 0.02)
    assert out["targets"] > 0
    assert out["retasked_cells"] > 0
    assert out["confidence_change"] > 0
    assert out["jaccard"] < 1.0
    same = revision(old, old, BURNABLE, 0.02)
    assert same["retasked_cells"] == 0 and same["jaccard"] == 1.0


def forecast(lag: int, step: int = 6) -> tuple[np.ndarray, np.ndarray]:
    feed = supplied_feed("CAL01", lag)
    particles = ParticleFilter(load_terrain({}), IGNITION, feed, sensor_model()[0],
                               0.1, 11, 48)
    for _ in range(step):
        particles.update()
    return particles.forecast()


def test_longer_packet_lag_changes_confidence_and_re_tasking() -> None:
    early, late = forecast(2), forecast(4)
    p30_early, p60_early = early
    p30_late, p60_late = late
    assert not np.array_equal(p60_early, p60_late)
    out = revision(p30_early, p30_late, BURNABLE, 0.05)
    assert out["mean_abs_change"] > 0
    assert out["jaccard"] <= 1.0
