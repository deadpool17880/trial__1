"""A* over the grid. Roads cost 1, everything else the crew's off-road penalty."""

import heapq
import math

import numpy as np

from ..physics.config import GRID
from ..physics.spread import NEIGHBOURS
from .crews import Cell


def ghat_cost(here: Cell, nxt: Cell, elevation: np.ndarray | None) -> float:
    """Uphill travel on a ghat step costs up to 1.5x; downhill costs nothing extra."""
    if elevation is None:
        return 1.0
    rise = float(elevation[nxt] - elevation[here])
    return 1.0 + 0.5 * min(1.0, max(0.0, rise) / 100.0)


def route(
    start: Cell, goal: Cell, roads: np.ndarray, blocked: np.ndarray, penalty: float,
    elevation: np.ndarray | None = None,
) -> list[Cell] | None:
    """Cheapest path excluding ``start``, or None if unreachable."""
    if start == goal:
        return []
    cost = {start: 0.0}
    parent: dict[Cell, Cell] = {}
    queue = [(0.0, start)]
    while queue:
        _, cell = heapq.heappop(queue)
        if cell == goal:
            path = [cell]
            while parent[path[-1]] != start:
                path.append(parent[path[-1]])
            return path[::-1]
        for d_row, d_col in NEIGHBOURS:
            nxt = (cell[0] + d_row, cell[1] + d_col)
            if not (0 <= nxt[0] < GRID and 0 <= nxt[1] < GRID) or blocked[nxt]:
                continue
            step = 1.0 if roads[nxt] else penalty * ghat_cost(cell, nxt, elevation)
            new = cost[cell] + math.hypot(d_row, d_col) * step
            if new < cost.get(nxt, math.inf):
                cost[nxt], parent[nxt] = new, cell
                d_r, d_c = abs(goal[0] - nxt[0]), abs(goal[1] - nxt[1])
                heapq.heappush(queue, (new + max(d_r, d_c) + 0.414 * min(d_r, d_c), nxt))
    return None
