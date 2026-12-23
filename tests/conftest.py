"""Shared fixtures."""

import numpy as np
import pytest

from fireline.physics.config import GRID
from fireline.physics.terrain import Terrain


def make_flat(**overrides: np.ndarray) -> Terrain:
    """Flat, uniform, dry grass with optional layer overrides."""
    layers = {
        "elevation": np.full((GRID, GRID), 1000.0),
        "fuel_density": np.full((GRID, GRID), 0.7),
        "fuel_moisture": np.full((GRID, GRID), 0.1),
        "land_cover": np.full((GRID, GRID), "grass"),
        "water": np.zeros((GRID, GRID), dtype=bool),
    }
    layers.update(overrides)
    return Terrain(**layers)


@pytest.fixture
def flat() -> Terrain:
    """Uniform landscape."""
    return make_flat()
