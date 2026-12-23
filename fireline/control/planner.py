"""Rolling-horizon search: each idle crew takes the line segment with the best score.

score = sum over segment of (P60 + 3 * WUI-nearby) * anchor bonus / (travel + cut steps)
"""

from dataclasses import dataclass

import numpy as np

from ..io.layers import synthetic_wui
from ..models.features import box_mean, distance_to
from ..models.forecast import new_spread
from ..physics.engine import Simulation
from ..physics.spread import NEIGHBOURS, downwind_unit
from .crews import Cell, Crew


@dataclass(frozen=True)
class Decision:
    """One assignment and why it was made."""

    step: int
    unit_id: str
    kind: str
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

    def __init__(self, params: list[np.ndarray], roads: np.ndarray) -> None:
        self.params, self.roads, self.wui = params, roads, synthetic_wui()

    def prepare(self, sim: Simulation) -> None:
        """Compute the shared risk picture for this step."""
        weather = sim.schedule.at(sim.step_index)
        _, p60 = new_spread(self.params, sim.terrain, sim.state, weather, sim.config)
        self.risk = p60
        self.distance = distance_to(sim.state == 1, 16)
        self.slope = sim.terrain.slope_deg()
        north, east = downwind_unit(weather.wind_from_deg)
        self.across = (-east, north)
        self.value = p60 + 0.02 + 3.0 * box_mean(self.wui, 3)

    def choose(self, sim: Simulation, crew: Crew, claimed: np.ndarray) -> tuple[list[Cell], dict] | None:
        """Best segment for one crew, searched over contour distances and start cells."""
        solid = sim.barrier | sim.line | claimed | (sim.wet > 0)
        allowed = (sim.state == 0) & ~solid & (self.distance >= 2)
        anchored = box_mean(sim.barrier | sim.line | claimed | self.roads, 1) > 0
        best, best_score = None, 0.0
        speed = crew.speed_m_per_min / 10 / crew.kind.offroad_penalty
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
