"""Coarse thermal footprints: one detection is evidence for an area, not for one cell."""

import numpy as np

from .physics.config import GRID, SpreadConfig
from .physics.terrain import Terrain

RADII = (1.875, 5.0)
"""Footprint radii in 100 m cells, for 375 m and 1000 m pixels. Fixed, not fitted."""


def footprint(counts: np.ndarray, terrain: Terrain) -> np.ndarray:
    """Share each detection over its possible footprint, weighted by fuel and slope.

    The two pixel sizes get equal weight. Each detection keeps a total mass of one;
    barrier cells get none.
    """
    weight = terrain.fuel_density * (1.0 + terrain.slope_deg() / 45.0)
    weight = np.where(terrain.barriers(SpreadConfig()), 0.0, weight)
    rows, cols = np.indices((GRID, GRID))
    out = np.zeros((GRID, GRID))
    for r, c in np.argwhere(counts > 0):
        distance = np.hypot(rows - r, cols - c)
        for radius in RADII:
            share = np.where(distance <= radius, weight, 0.0)
            total = share.sum()
            if total > 0:
                out += counts[r, c] / len(RADII) * share / total
    return out
