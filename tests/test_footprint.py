"""A detection is spread over its footprint and never lands on a barrier."""

import numpy as np

from fireline.footprint import footprint
from fireline.io.clean import load_terrain
from fireline.physics.config import SpreadConfig


def test_footprint_keeps_mass_and_covers_more_than_one_cell() -> None:
    terrain = load_terrain({})
    counts = np.zeros((64, 64))
    counts[32, 32] = 1.0
    out = footprint(counts, terrain)
    assert np.isclose(out.sum(), 1.0)
    assert (out > 0).sum() > 9
    assert not out[terrain.barriers(SpreadConfig())].any()
