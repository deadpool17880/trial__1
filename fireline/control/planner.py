"""Rolling-horizon search: each idle crew takes the line segment with the best score.

score = sum over segment of (P60 + 3 * WUI-nearby) * anchor bonus / (travel + cut steps)

The closing phase (:meth:`Planner.close`) is the default. It has two stages:
1. ``head``: one straight line across the wind, ahead of the fire head.
2. ``flank``: a ring around the fire once the head line is complete and held.
"""

from dataclasses import dataclass

import numpy as np

from ..io.layers import synthetic_wui
from ..models.features import box_mean, distance_to
from ..models.forecast import new_spread
from ..physics.config import GRID
from ..physics.engine import Simulation
from ..physics.spread import NEIGHBOURS, downwind_unit
from . import closing
from .crews import Cell, Crew


@dataclass(frozen=True)
class Decision:
    """One assignment and why it was made."""

    step: int
    unit_id: str
    kind: str
    phase: str
    cell: Cell
    cells: int
    risk: float
    slope_deg: float
    anchor: str
    wui_cells: int
    reason: str


def segment(start: Cell, allowed: np.ndarray, across: tuple[float, float], length: int) -> list[Cell]:
    """Grow from ``start`` both ways, preferring steps across the wind."""
    cells = [start]
    for sign in (1, -1):
        here = start
        while len(cells) < (length + 1) // 2 if sign == 1 else len(cells) < length:
            options = [
                (sign * (dr * across[0] + dc * across[1]) / np.hypot(dr, dc), (here[0] + dr, here[1] + dc))
                for dr, dc in NEIGHBOURS
                if 0 <= here[0] + dr < 64 and 0 <= here[1] + dc < 64
            ]
            options = [(a, c) for a, c in options if a > 0.3 and allowed[c] and c not in cells]
            if not options:
                break
            here = max(options)[1]
            cells.append(here)
    return cells


class Planner:
    """Forecast-driven dispatch."""

    def __init__(
        self, params: list[np.ndarray], roads: np.ndarray, priority: np.ndarray | None = None
    ) -> None:
        self.params, self.roads = params, roads
        self.wui = synthetic_wui() if priority is None else priority
        self.origin: tuple[int, int] | None = None
        self.ring_radius = 0
        self.ring_mask: np.ndarray | None = None
        self.ring_version = 0
        self.arcs: dict[str, list[Cell]] = {}
        self.breaches = 0

    def suggest_radius(self, sim: Simulation, crews: list[Crew]) -> int:
        """Ring radius in cells: just beyond where the first crew can arrive."""
        flame = np.argwhere(sim.state == 1)
        spare = []
        for crew in crews:
            speed = crew.offroad_speed_m_per_min / 10
            spare.append(float(np.hypot(*(flame - crew.position).T).min()) / speed)
        return int(np.clip(np.ceil(min(spare)) + 2, 5, 12))

    def assign_arcs(self, sim: Simulation, radius: int, crews: list[Crew]) -> None:
        """Give each crew a fixed arc of the ring, so the ring has no gaps."""
        ring = self.ring(sim, radius)
        cells = np.argwhere(ring)
        if not len(cells):
            return
        angle = np.arctan2(cells[:, 0] - self.origin[0], cells[:, 1] - self.origin[1])
        ordered = cells[np.argsort(angle)]
        cuts = np.linspace(0, len(ordered), len(crews) + 1).astype(int)
        for crew, start, stop in zip(sorted(crews, key=lambda c: c.unit_id), cuts[:-1], cuts[1:]):
            self.arcs[crew.unit_id] = [(int(r), int(c)) for r, c in ordered[start:stop]]

    def ring(self, sim: Simulation, radius: int) -> np.ndarray:
        """Frozen square containment line around the ignition, widened on a breach."""
        if self.origin is None:
            flame = np.argwhere(sim.state == 1)
            self.origin = (int(round(flame[:, 0].mean())), int(round(flame[:, 1].mean())))
            self.ring_radius = radius
        burning = np.argwhere(sim.state == 1)
        if len(burning):
            # Ignore a few spot fires: only the main body passing widens the ring.
            spread = np.abs(burning - np.array(self.origin)).max(axis=1)
            furthest = int(np.percentile(spread, 90))
            if furthest > self.ring_radius:
                self.ring_radius = furthest + 3
                self.ring_mask = None
                self.breaches += 1
        if self.ring_mask is None:
            rows, cols = np.ogrid[:GRID, :GRID]
            dist = np.maximum(np.abs(rows - self.origin[0]), np.abs(cols - self.origin[1]))
            self.ring_mask = dist == self.ring_radius
            self.ring_version += 1
        return self.ring_mask

    def prepare(self, sim: Simulation) -> None:
        """Compute the shared risk picture for this step."""
        weather = sim.schedule.at(sim.step_index)
        self.p30, p60 = new_spread(self.params, sim.terrain, sim.state, weather, sim.config)
        self.risk = p60
        self.distance = distance_to(sim.state == 1, 16)
        self.slope = sim.terrain.slope_deg()
        north, east = downwind_unit(weather.wind_from_deg)
        self.across = (-east, north)
        self.value = p60 + 0.02 + 3.0 * box_mean(self.wui, 3)

    def pick(
        self, sim: Simulation, crew: Crew, free: np.ndarray, claimed: np.ndarray,
        joined: np.ndarray, p_bonus: np.ndarray, start: Cell | None = None,
    ) -> tuple[list[Cell], dict] | None:
        """Nearest patch of free line to this crew, joined to anchors if possible."""
        if start is None:
            speed = crew.offroad_speed_m_per_min / 10
            seeds = np.argwhere(free & joined)
            if not len(seeds):
                seeds = np.argwhere(free)
                rank = p_bonus[free] - np.hypot(*(seeds - crew.position).T) / speed
            else:
                rank = -np.hypot(*(seeds - crew.position).T) / speed
            start = tuple(int(v) for v in seeds[int(np.argmax(rank))])
        best = closing.patch(start, free, min(crew.load, 12))
        if not best:
            return None
        first = best[0]
        near = {"barrier": sim.barrier, "road": self.roads, "control line": sim.line | claimed}
        joins = [k for k, m in near.items() if any(m[c] for c in best)]
        reach = np.zeros_like(self.wui)
        for cell in best:
            reach[max(cell[0] - 4, 0):cell[0] + 5, max(cell[1] - 4, 0):cell[1] + 5] = True
        return best, {
            "risk": float(max(self.p30[c] for c in best)),
            "slope": float(self.slope[first]),
            "anchor": ", ".join(joins) if joins else "none",
            "wui": int((reach & self.wui).sum()),
        }

    def close(
        self, sim: Simulation, crew: Crew, claimed: np.ndarray, radius: int = 8
    ) -> tuple[list[Cell], dict] | None:
        """Closing phase: anchor the head line, then close the flanks.

        Returns None when there is no free line for this crew.
        """
        solid = sim.barrier | sim.line | claimed | (sim.wet > 0)
        joined = closing.anchors(sim, claimed)
        ring = self.ring(sim, radius)
        free = ring & (sim.state == 0) & ~solid
        arc = [cell for cell in self.arcs.get(crew.unit_id, []) if free[cell]]
        start = None
        if arc:
            # Stay on the line: cut the nearest free cell of our own arc.
            start = min(arc, key=lambda c: (c[0] - crew.position[0]) ** 2 + (c[1] - crew.position[1]) ** 2)
        if start is not None:
            return self.pick(sim, crew, free, claimed, joined, self.p30, start)
        if not free.any():
            return None
        return self.pick(sim, crew, free, claimed, joined, self.p30)

    def choose(self, sim: Simulation, crew: Crew, claimed: np.ndarray) -> tuple[list[Cell], dict] | None:
        """Best segment for one crew, searched over contour distances and start cells."""
        solid = sim.barrier | sim.line | claimed | (sim.wet > 0)
        allowed = (sim.state == 0) & ~solid & (self.distance >= 2)
        anchored = box_mean(sim.barrier | sim.line | claimed | self.roads, 1) > 0
        best, best_score = None, 0.0
        speed = crew.offroad_speed_m_per_min / 10
        for ring in (2, 3, 5, 7):
            band = allowed & (self.distance == ring)
            starts = np.argwhere(band)
            if not len(starts):
                continue
            travel = np.hypot(*(starts - crew.position).T) / speed
            rank = self.value[band] * np.where(anchored[band], 1.5, 1.0) / (1 + travel)
            for i in np.argsort(rank)[::-1][:5]:
                cells = segment(tuple(int(v) for v in starts[i]), band, self.across,
                                min(crew.load, 8))
                steps = travel[i] + len(cells) / crew.kind.cells_per_step
                # The fire advances under one cell per step at this distance (assumed).
                if steps > 2.5 * ring:
                    continue
                gain = sum(self.value[c] * (1.5 if anchored[c] else 1.0) for c in cells)
                score = gain / (1 + steps)
                if score > best_score:
                    best, best_score = cells, score
        if best is None:
            return None
        first = best[0]
        near = {
            "road": self.roads, "barrier": sim.barrier, "control line": sim.line | claimed
        }
        anchor = next((k for k, m in near.items() if any(m[c] for c in best)), "none")
        reach = np.zeros_like(self.wui)
        for cell in best:
            reach[max(cell[0] - 4, 0):cell[0] + 5, max(cell[1] - 4, 0):cell[1] + 5] = True
        return best, {
            "risk": float(max(self.risk[c] for c in best)),
            "slope": float(self.slope[first]),
            "anchor": anchor,
            "wui": int((reach & self.wui).sum()),
        }
