"""SYNTHETIC roads and homes (WUI): the supplied data has neither."""

import numpy as np

from ..physics.config import GRID


def synthetic_roads() -> np.ndarray:
    """Two straight roads. They only stop fire while a crew holds them."""
    roads = np.zeros((GRID, GRID), dtype=bool)
    roads[10, :] = True
    roads[:, 50] = True
    return roads


def synthetic_wui() -> np.ndarray:
    """Two assumed settlement blocks used for priority and false-alarm scoring."""
    wui = np.zeros((GRID, GRID), dtype=bool)
    wui[44:50, 42:48] = True
    wui[14:19, 14:19] = True
    return wui
