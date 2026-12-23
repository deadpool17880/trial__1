"""Labelled synthetic landscape used until the supplied data is wired in."""

import numpy as np

from .physics.config import CELL_M, GRID
from .physics.terrain import Terrain


def synthetic_terrain(seed: int) -> Terrain:
    """SYNTHETIC hills, mixed fuel, a lake and a rock outcrop. Not survey data."""
    rng = np.random.default_rng([seed, 9001])
    y, x = np.mgrid[0:GRID, 0:GRID] * CELL_M
    elevation = 1800 + 180 * np.sin(x / 900) * np.cos(y / 1100) + 0.03 * y
    cover = rng.choice(np.array(["forest", "shrub", "grass"]), size=(GRID, GRID))
    cover[44:50, 40:52] = "rock"
    water = np.zeros((GRID, GRID), dtype=bool)
    water[12:18, 40:50] = True
    return Terrain(
        elevation=elevation,
        fuel_density=rng.uniform(0.3, 0.9, (GRID, GRID)),
        fuel_moisture=rng.uniform(0.10, 0.28, (GRID, GRID)),
        land_cover=cover,
        water=water,
    )
