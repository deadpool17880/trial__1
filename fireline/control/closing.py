"""Closing phase: cut the advancing front, tie the ends to anchors, close the ring."""

import numpy as np

from ..physics.config import GRID
from ..physics.engine import Simulation
from ..physics.spread import NEIGHBOURS
from .crews import Cell

REACH = 2
"""Default look-ahead in cells ahead of the flame."""

MAX_REACH = 8
"""Furthest look-ahead we will use, so a slow crew can still arrive first."""


def shifted(mask: np.ndarray, d_row: int, d_col: int) -> np.ndarray:
    """Move a boolean grid by (d_row, d_col); the vacated edge becomes False."""
    out = np.zeros_like(mask)
    rows, cols = mask.shape
    out[max(d_row, 0):rows + min(d_row, 0), max(d_col, 0):cols + min(d_col, 0)] = mask[
        max(-d_row, 0):rows + min(-d_row, 0), max(-d_col, 0):cols + min(-d_col, 0)
    ]
    return out


def fire_distance(burning: np.ndarray, cap: int = REACH) -> np.ndarray:
    """Chebyshev distance in cells from the flame; ``cap + 1`` when further away."""
    far = cap + 1
    dist = np.full((GRID, GRID), far, dtype=np.int16)
    dist[burning] = 0
    for d in range(1, cap + 1):
        reached = np.zeros((GRID, GRID), dtype=bool)
        for d_row, d_col in NEIGHBOURS:
            reached |= shifted(dist == d - 1, d_row, d_col)
        dist[reached & (dist == far)] = d
    return dist


def front(
    sim: Simulation, claimed: np.ndarray, reach: int = REACH
) -> tuple[np.ndarray, np.ndarray]:
    """Distance to the flame, and the free cells within ``reach`` that we can line."""
    dist = fire_distance(sim.state == 1, reach)
    solid = sim.barrier | sim.line | claimed | (sim.wet > 0)
    return dist, (sim.state == 0) & ~solid & (dist >= 1) & (dist <= reach)


def anchors(sim: Simulation, claimed: np.ndarray) -> np.ndarray:
    """Cells that touch a barrier, an existing line, or the grid edge."""
    solid = sim.barrier | sim.line | claimed
    out = np.zeros((GRID, GRID), dtype=bool)
    for d_row, d_col in NEIGHBOURS:
        out |= shifted(solid, d_row, d_col)
    edge = np.zeros((GRID, GRID), dtype=bool)
    edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True
    return out | edge


def head_line(sim: Simulation, lead: int, half_width: int) -> tuple[np.ndarray, float]:
    """Straight line across the wind, ``lead`` cells downwind of the head.

    Returns the line mask and the projection of the furthest burning cell, which
    the caller compares later to detect that the fire has passed the line.
    """
    from ..physics.spread import downwind_unit

    weather = sim.schedule.at(sim.step_index)
    north, east = downwind_unit(weather.wind_from_deg)
    rows, cols = np.ogrid[:GRID, :GRID]
    along = rows * north + cols * east          # axis of the wind
    across = -rows * east + cols * north        # axis across the wind
    burning = sim.state > 0
    head = float(along[burning].max())
    middle = float(across[burning].mean())
    centre = head + lead
    target = np.abs(along - centre) <= 0.6
    target &= np.abs(across - middle) <= half_width
    return target, head


def patch(start: Cell, free: np.ndarray, length: int) -> list[Cell]:
    """The ``length`` free cells nearest ``start``, nearest first.

    A patch is two or three cells wide where the ring is ragged, so the segments
    still meet when one crew finishes and the next starts.
    """
    cells = np.argwhere(free)
    if not len(cells):
        return []
    near = np.argsort(np.hypot(*(cells - np.array(start)).T))[:length]
    return [(int(cells[i][0]), int(cells[i][1])) for i in near]


def grow(start: Cell, allowed: np.ndarray, dist: np.ndarray, length: int) -> list[Cell]:
    """Grow a joined line of at most ``length`` cells along the flame front."""
    cells = [start]
    here, level = start, int(dist[start])
    for _ in range(length - 1):
        best, best_score = None, -1e9
        for d_row, d_col in NEIGHBOURS:
            nxt = (here[0] + d_row, here[1] + d_col)
            if not (0 <= nxt[0] < GRID and 0 <= nxt[1] < GRID):
                continue
            if not allowed[nxt] or nxt in cells:
                continue
            joined = sum(
                1 for cell in cells
                if max(abs(cell[0] - nxt[0]), abs(cell[1] - nxt[1])) == 1
            )
            score = -abs(int(dist[nxt]) - level) + 2.0 * joined
            if score > best_score:
                best, best_score = nxt, score
        if best is None:
            break
        cells.append(best)
        here = best
    return cells
