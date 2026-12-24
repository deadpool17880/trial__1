"""Minimum-cut firebreak placement.

The smallest set of unburned burnable cells whose removal disconnects the
burning region from the open edge of the map.  This is the optimal (in cell
count) indirect-attack line for the *current* fire state: it uses terrain
barriers and the map edge as anchors, so it is often far shorter than a
square ring around the ignition.

The cut is recomputed from the live fire state, so it tracks a moving front.
It is an upper bound on what is achievable in one step only in the sense that
the crews still have to physically cut the cells before the fire reaches them.
"""

from __future__ import annotations

from collections import deque

import numpy as np

from ..physics.config import GRID
from ..physics.engine import BURNING, Simulation

_NEIGHBOURS8 = ((-1, 0), (1, 0), (0, -1), (0, 1),
                (-1, -1), (-1, 1), (1, -1), (1, 1))


class _Dinic:
    def __init__(self, n: int) -> None:
        self.n = n
        self.adj: list[list[list[int]]] = [[] for _ in range(n)]

    def add_edge(self, u: int, v: int, c: int) -> None:
        self.adj[u].append([v, c, len(self.adj[v])])
        self.adj[v].append([u, 0, len(self.adj[u]) - 1])

    def max_flow(self, s: int, t: int) -> int:
        flow = 0
        while self._bfs(s, t):
            self._it = [0] * self.n
            while True:
                pushed = self._dfs(s, t, 10 ** 9)
                if not pushed:
                    break
                flow += pushed
        return flow

    def _bfs(self, s: int, t: int) -> bool:
        self._level = [-1] * self.n
        self._level[s] = 0
        q = deque([s])
        while q:
            u = q.popleft()
            for v, c, _ in self.adj[u]:
                if c > 0 and self._level[v] < 0:
                    self._level[v] = self._level[u] + 1
                    q.append(v)
        return self._level[t] >= 0

    def _dfs(self, u: int, t: int, f: int) -> int:
        if u == t:
            return f
        while self._it[u] < len(self.adj[u]):
            e = self.adj[u][self._it[u]]
            v, c, rev = e
            if c > 0 and self._level[v] == self._level[u] + 1:
                pushed = self._dfs(v, t, min(f, c))
                if pushed:
                    e[1] -= pushed
                    self.adj[v][rev][1] += pushed
                    return pushed
            self._it[u] += 1
        return 0

    def reachable(self, s: int) -> set[int]:
        seen: set[int] = set()
        stack = [s]
        while stack:
            u = stack.pop()
            if u in seen:
                continue
            seen.add(u)
            for v, c, _ in self.adj[u]:
                if c > 0 and v not in seen:
                    stack.append(v)
        return seen


def min_cut_cells(sim: Simulation) -> list[tuple[int, int]]:
    """Return the cells to cut to separate the burning region from the map edge."""
    barrier = sim.barrier
    state = sim.state
    N = GRID * GRID
    SRC = 2 * N
    SNK = 2 * N + 1
    dinic = _Dinic(2 * N + 2)
    INF = 10 ** 9

    def nid(r: int, c: int) -> int:
        return r * GRID + c

    for r in range(GRID):
        for c in range(GRID):
            i = nid(r, c)
            if barrier[r, c]:
                continue
            # node capacity 1 (cost to cut) for unburned cells
            cap = 1
            if state[r, c] == BURNING:
                cap = INF  # already burning: cannot "cut" the fire itself
            dinic.add_edge(2 * i, 2 * i + 1, cap)

    for r in range(GRID):
        for c in range(GRID):
            if barrier[r, c]:
                continue
            i = nid(r, c)
            for dr, dc in _NEIGHBOURS8:
                nr, nc = r + dr, c + dc
                if 0 <= nr < GRID and 0 <= nc < GRID and not barrier[nr, nc]:
                    j = nid(nr, nc)
                    dinic.add_edge(2 * i + 1, 2 * j, INF)

    for r in range(GRID):
        for c in range(GRID):
            if state[r, c] == BURNING:
                dinic.add_edge(SRC, 2 * nid(r, c), INF)

    for r in range(GRID):
        for c in range(GRID):
            if r == 0 or r == GRID - 1 or c == 0 or c == GRID - 1:
                if not barrier[r, c]:
                    dinic.add_edge(2 * nid(r, c) + 1, SNK, INF)

    dinic.max_flow(SRC, SNK)
    seen = dinic.reachable(SRC)

    cut: list[tuple[int, int]] = []
    for r in range(GRID):
        for c in range(GRID):
            if barrier[r, c] or state[r, c] != 0:
                continue
            i = nid(r, c)
            if (2 * i in seen) and (2 * i + 1 not in seen):
                cut.append((r, c))
    return cut
