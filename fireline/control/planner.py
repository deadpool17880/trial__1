"""Rolling-horizon search: each idle crew takes the line segment with the best score.

score = sum over segment of (P60 + 3 * WUI-nearby) * anchor bonus / (travel + cut steps)

The closing phase (:meth:`Planner.close`) is the default. It has two stages:
1. ``head``: one straight line across the wind, ahead of the fire head.
2. ``flank``: a ring around the fire once the head line is complete and held.

The ring radius comes from :mod:`fireline.control.feasibility`, so the planner
states whether a closing ring can be finished before the fire arrives.
"""

from dataclasses import dataclass

import numpy as np

from ..io.layers import synthetic_priority, synthetic_ridge, synthetic_wui
from ..models.features import box_mean, distance_to
from ..models.forecast import new_spread
from ..physics.config import GRID
from ..physics.engine import Simulation
from ..physics.spread import NEIGHBOURS, downwind_unit
from . import arrival, closing, dispatch, feasibility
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
        self.uses_default_priority = priority is None
        self.wui = synthetic_wui() if priority is None else priority
        self.origin: tuple[int, int] | None = None
        self.ring_radius = 0
        self.ring_mask: np.ndarray | None = None
        self.ring_version = 0
        self.arc_key: tuple[int, int] | None = None
        self.arcs: dict[str, list[Cell]] = {}
        self.breaches = 0
        self.feasible: feasibility.Feasibility | None = None
        self.regime: str = "intercept"
        self.arrival: np.ndarray | None = None
        self.mincut_cells: list[Cell] = []
        self.crews: list[Crew] = []
        self.steps = 36
        self.adopted = False

    def spread_rate(self, sim: Simulation) -> float:
        """Observed spread in cells per step, p90 of the flame's distance from the origin."""
        if self.origin is None or sim.step_index < 1:
            return 0.5
        flame = np.argwhere(sim.state > 0)
        if not len(flame):
            return 0.5
        reach = np.abs(flame - np.array(self.origin)).max(axis=1)
        return max(0.05, float(np.percentile(reach, 90) + 1) / sim.step_index)

    def travel_steps(self, sim: Simulation, crews: list[Crew]) -> float:
        """Ten-minute steps for the slowest useful unit to drive to the flame."""
        flame = np.argwhere(sim.state == 1)
        if not len(flame) or not crews:
            return 0.0
        worst = 0.0
        for crew in crews:
            cells = float(np.hypot(*(flame - crew.position).T).min())
            worst = max(worst, cells / max(crew.offroad_speed_m_per_min / 10, 1e-6))
        return worst

    def plan_ring(self, sim: Simulation, crews: list[Crew], steps: int = 36) -> int:
        """Pick the ring radius from a feasibility estimate and record the verdict.

        A feasible ring gets its own radius. When no ring is feasible the planner
        keeps the cheap chase (the radius the first crew can reach) and records
        the reason, so the decision log shows an unclosable ring rather than a
        silent failure.
        """
        spread = self.spread_rate(sim)
        travel = self.travel_steps(sim, crews)
        self.crews, self.steps = crews, steps
        self.feasible = feasibility.choose_radius(crews, spread, steps, travel)
        radius = self.feasible.radius if self.feasible.feasible else self.suggest_radius(sim, crews)
        if self.origin is None:
            flame = np.argwhere(sim.state == 1)
            self.origin = (int(round(flame[:, 0].mean())), int(round(flame[:, 1].mean())))
            # ring() only sets the first radius itself when the origin is still unset.
            self.ring_radius = radius
        return radius

    def suggest_radius(self, sim: Simulation, crews: list[Crew]) -> int:
        """Ring radius in cells: just beyond where the first crew can arrive."""
        flame = np.argwhere(sim.state == 1)
        spare = []
        for crew in crews:
            speed = crew.offroad_speed_m_per_min / 10
            spare.append(float(np.hypot(*(flame - crew.position).T).min()) / speed)
        return int(np.clip(np.ceil(min(spare)) + 2, 5, 12))

    arc_span_deg: float = 30.0
    """Half-width of the head sector that gets crews; the rest is left to spread."""

    def assign_arcs(self, sim: Simulation, radius: int, crews: list[Crew]) -> None:
        """Give each crew an arc of the ring, concentrated on the head sector.

        The fire cannot be enclosed in this benchmark, so line behind the fire is
        wasted work: it would only stop spread that no longer reaches open fuel.
        Crews therefore share the ring cells within ``arc_span_deg`` of the
        downwind direction, and the flanks are left alone.
        """
        ring = self.ring(sim, radius)
        cells = np.argwhere(ring)
        if not len(cells):
            return
        if self.arc_span_deg <= 0:
            # No fixed arcs: every idle crew takes the best free cell it can
            # reach, with deconfliction in the runner. Used for the ablation.
            self.arcs.clear()
            self.arc_key = (self.ring_version,
                            round(sim.schedule.at(sim.step_index).wind_from_deg / 30.0))
            return
        north, east = downwind_unit(sim.schedule.at(sim.step_index).wind_from_deg)
        # A ring the crews can finish is worth closing, so it gets the full
        # perimeter. An unreachable ring is not, so crews take the head only.
        span = 180.0 if (self.feasible is not None and self.feasible.feasible) else self.arc_span_deg
        offset = cells - np.array(self.origin)
        length = np.hypot(offset[:, 0], offset[:, 1])
        length[length == 0] = 1.0
        cos = (offset @ np.array([north, east])) / length
        angle = np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))
        keep = angle <= span
        if keep.sum() < len(crews):
            keep = angle <= min(140.0, 2 * self.arc_span_deg)
        picked = cells[keep]
        order = np.argsort(np.arctan2(picked[:, 0] - self.origin[0], picked[:, 1] - self.origin[1]))
        ordered = picked[order]
        cuts = np.linspace(0, len(ordered), len(crews) + 1).astype(int)
        for crew, start, stop in zip(sorted(crews, key=lambda c: c.unit_id), cuts[:-1], cuts[1:]):
            self.arcs[crew.unit_id] = [(int(r), int(c)) for r, c in ordered[start:stop]]
        # Re-plan the head sector when the ring grows or the wind turns.
        self.arc_key = (self.ring_version, round(sim.schedule.at(sim.step_index).wind_from_deg / 30.0))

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
        if self.uses_default_priority:
            self.wui = synthetic_priority()
        # A ridge is a cheap anchor, not an asset: line tied to it is favoured.
        self.ridge = synthetic_ridge(sim.terrain.elevation)
        self.value = p60 + 0.02 + 3.0 * box_mean(self.wui, 3)
        # Median predicted arrival time per cell, used to reject line the fire
        # would reach before the crew can finish it.
        self.arrival = arrival.arrival_field(self.p30, sim.state == 1)
        if self.origin is not None and self.crews:
            # Re-assess as the fire develops. At step 0 there is no measured spread
            # yet, so the first estimates cannot be trusted. After three steps the
            # planner commits once to a closable ring if the observed spread shows one.
            if sim.step_index >= 3:
                self.feasible = feasibility.choose_radius(
                    self.crews, self.spread_rate(sim), self.steps,
                    self.travel_steps(sim, self.crews))
                if (self.feasible.feasible and not self.adopted
                        and self.feasible.radius != self.ring_radius):
                    self.ring_radius, self.ring_mask = self.feasible.radius, None
                    self.ring_version += 1
                    self.adopted = True
        # Regime-aware dispatch: pick the operating regime from feasibility + map state.
        wui_risk = dispatch.wui_at_risk(self.wui, sim.state == 1)
        # Classify near-static from the configured base spread rate, which is
        # comparable to the containment boundary sweep; the instantaneous
        # observed rate is too noisy in the first steps.
        base_spread = float(getattr(sim.config, "base_rate", self.spread_rate(sim)))
        self.regime = dispatch.choose_regime(
            self.feasible, wui_risk, spread_rate=base_spread).regime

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
        reach = np.zeros((GRID, GRID), dtype=bool)
        for cell in best:
            reach[max(cell[0] - 4, 0):cell[0] + 5, max(cell[1] - 4, 0):cell[1] + 5] = True
        return best, {
            "risk": float(max(self.p30[c] for c in best)),
            "slope": float(self.slope[first]),
            "anchor": ", ".join(joins) if joins else "none",
            "wui": int((reach & (self.wui > 0)).sum()),
        }

    def intercept(
        self, sim: Simulation, crew: Crew, claimed: np.ndarray
    ) -> tuple[list[Cell], dict] | None:
        """Cut line where the forecast fire arrives after this crew can finish.

        Only cells whose predicted arrival time is later than the crew's travel
        plus cutting time are allowed. The segment is laid across the wind and
        scored by expected loss avoided per step of work, so a crew does not
        spend its shift on ground the fire reaches first.
        """
        if self.arrival is None:
            return None
        solid = sim.barrier | sim.line | claimed | (sim.wet > 0)
        open_cells = (sim.state == 0) & ~solid
        rows, cols = np.nonzero(open_cells)
        if not len(rows):
            return None
        speed = crew.offroad_speed_m_per_min / 10
        length = int(min(crew.load, 8))
        cut = length / max(1, crew.kind.cells_per_step)
        travel = arrival.travel_steps(crew.position, rows, cols, speed)
        late = arrival.feasible_mask(self.arrival[rows, cols], travel, cut)
        if not late.any():
            return None
        score = np.where(late, self.value[rows, cols] / (1.0 + travel + cut), 0.0)
        grid_rows, grid_cols = np.indices((GRID, GRID))
        allowed = open_cells & arrival.feasible_mask(
            self.arrival, arrival.travel_steps(crew.position, grid_rows, grid_cols, speed), cut)
        best, best_score = None, 0.0
        for i in np.argsort(score)[::-1][:8]:
            start = (int(rows[i]), int(cols[i]))
            cells = segment(start, allowed, self.across, length)
            if not cells:
                continue
            steps = travel[i] + len(cells) / max(1, crew.kind.cells_per_step)
            if steps >= self.arrival[start]:
                continue
            gain = sum(self.value[c] for c in cells)
            if any(sim.barrier[c] or sim.line[c] for c in cells):
                gain *= 1.5
            value = gain / (1.0 + steps)
            if value > best_score:
                best, best_score = cells, value
                chosen = (start, steps)
        if best is None:
            return None
        first = best[0]
        near = {"road": self.roads, "barrier": sim.barrier, "control line": sim.line | claimed}
        anchor = next((k for k, m in near.items() if any(m[c] for c in best)), "none")
        reach = np.zeros((GRID, GRID), dtype=bool)
        for cell in best:
            reach[max(cell[0] - 4, 0):cell[0] + 5, max(cell[1] - 4, 0):cell[1] + 5] = True
        return best, {
            "risk": float(max(self.p30[c] for c in best)),
            "slope": float(self.slope[first]),
            "anchor": anchor,
            "wui": int((reach & (self.wui > 0)).sum()),
            "arrival_steps": round(float(self.arrival[chosen[0]]), 1),
            "work_steps": round(float(chosen[1]), 1),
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

    def direct(
        self, sim: Simulation, crew: Crew, claimed: np.ndarray
    ) -> tuple[list[Cell], dict] | None:
        """Direct attack next to the flame for near-static fires.

        Adjacent unburned cells are cut first, but they are ordered so that
        high-value (WUI/asset) cells and anchored cells are handled before
        low-value ground. This keeps the plan from leaving the assets that
        matter most to burn while it chases the flame.
        """
        flames = np.argwhere(sim.state == 1)
        if not len(flames):
            return None
        order = np.argsort(np.hypot(*(flames - crew.position).T))
        solid = sim.barrier | sim.line | claimed | (sim.wet > 0)
        cells: list[Cell] = []
        for idx in order:
            flame = flames[idx]
            nbrs = [
                (int(flame[0]) + r, int(flame[1]) + c)
                for r in (-1, 0, 1) for c in (-1, 0, 1)
                if 0 <= flame[0] + r < GRID and 0 <= flame[1] + c < GRID
            ]
            nbrs = [c for c in nbrs if sim.state[c] == 0 and not solid[c] and c not in cells]
            nbrs.sort(key=lambda c: (-(self.value[c] if hasattr(self, "value") else 0.0),
                                     (c[0] - crew.position[0]) ** 2 + (c[1] - crew.position[1]) ** 2))
            for cell in nbrs:
                if cell in cells:
                    continue
                cells.append(cell)
                if len(cells) >= crew.load:
                    break
            if len(cells) >= crew.load:
                break
        if not cells:
            return None
        cells = cells[: crew.load]
        first = cells[0]
        near = {"road": self.roads, "barrier": sim.barrier, "control line": sim.line | claimed}
        anchor = next((k for k, m in near.items() if any(m[c] for c in cells)), "none")
        reach = np.zeros((GRID, GRID), dtype=bool)
        for cell in cells:
            reach[max(cell[0] - 4, 0):cell[0] + 5, max(cell[1] - 4, 0):cell[1] + 5] = True
        return cells, {
            "risk": float(max(self.p30[c] for c in cells)) if hasattr(self, "p30") else 0.0,
            "slope": float(self.slope[first]) if hasattr(self, "slope") else 0.0,
            "anchor": anchor,
            "wui": int((reach & (self.wui > 0)).sum()) if hasattr(self, "wui") else 0,
        }

    def choose(
        self, sim: Simulation, crew: Crew, claimed: np.ndarray
    ) -> tuple[list[Cell], dict] | None:
        """Best segment for one crew, searched over contour distances and start cells."""
        solid = sim.barrier | sim.line | claimed | (sim.wet > 0)
        allowed = (sim.state == 0) & ~solid & (self.distance >= 2)
        anchored = box_mean(sim.barrier | sim.line | claimed | self.roads | self.ridge, 1) > 0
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
        reach = np.zeros((GRID, GRID), dtype=bool)
        for cell in best:
            reach[max(cell[0] - 4, 0):cell[0] + 5, max(cell[1] - 4, 0):cell[1] + 5] = True
        return best, {
            "risk": float(max(self.risk[c] for c in best)),
            "slope": float(self.slope[first]),
            "anchor": anchor,
            "wui": int((reach & (self.wui > 0)).sum()),
        }
