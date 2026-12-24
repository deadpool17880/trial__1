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


def synthetic_tea() -> np.ndarray:
    """Two assumed tea-estate blocks. The supplied data has no crop layer."""
    tea = np.zeros((GRID, GRID), dtype=bool)
    tea[20:25, 44:49] = True
    tea[52:57, 12:18] = True
    return tea


def synthetic_ridge(elevation: np.ndarray, share: float = 0.15) -> np.ndarray:
    """The highest ``share`` of cells, used as assumed fire-break ridges."""
    return elevation >= float(np.quantile(elevation, 1.0 - share))


def synthetic_priority(elevation: np.ndarray | None = None) -> np.ndarray:
    """Assumed protection order: homes 1.0, tea estates 0.6.

    Ridges are not assets: they are used as line anchors in the planner, so they
    do not enter the priority value. The supplied data has no crop or building
    layer; these blocks are assumed and the same for every strategy.
    """
    return np.clip(synthetic_wui().astype(float) + 0.6 * synthetic_tea(), 0.0, 1.0)
