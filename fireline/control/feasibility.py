"""Can the crews close a perimeter before the fire crosses it?

The estimate is an upper bound. It gives every crew its full capacity, no
unplanned idle time and one return trip per load. A negative slack is therefore
strong evidence that the ring cannot be finished; a positive slack is a plan that
is possible in principle, not a promise.
"""

import math
from dataclasses import dataclass

from .crews import Crew


@dataclass(frozen=True)
class Feasibility:
    """One containment estimate: cells needed, steps available, slack."""

    radius: int
    perimeter: int
    arrival_steps: float
    line_steps: float
    travel_steps: float
    budget_cells: int
    slack_steps: float
    feasible: bool
    reason: str

    def as_dict(self) -> dict:
        """Plain values for JSON output, including the closure deficit."""
        return {
            "cut_rate_cells_per_step": round(self.perimeter / max(self.line_steps, 1e-6), 2),
            "deficit_cells": max(
                0, self.perimeter - int(self.perimeter / max(self.line_steps, 1e-6)
                                        * self.arrival_steps)),
            "radius": self.radius,
            "perimeter_cells": self.perimeter,
            "arrival_steps": round(self.arrival_steps, 1),
            "line_steps": round(self.line_steps, 1),
            "travel_steps": round(self.travel_steps, 1),
            "budget_cells": self.budget_cells,
            "slack_steps": round(self.slack_steps, 1),
            "feasible": self.feasible,
            "reason": self.reason,
        }


def perimeter_cells(radius: int) -> int:
    """Cells on the square ring at Chebyshev ``radius`` around one cell."""
    return 8 * radius


def crew_rate(crew: Crew, travel_steps: float = 0.0) -> float:
    """Cells of line per step for one crew over a full work cycle.

    One cycle is: drive out, cut a full load, then refill and rest. Travel counts
    twice per load, because every load ends away from the hub or the base.
    """
    work = math.ceil(crew.capacity / max(1, crew.kind.cells_per_step))
    rest = math.ceil(crew.cooldown_min / 10)
    refill = crew.refill_steps if crew.kind.name == "aerial" else 0
    cycle = work + rest + refill + 2.0 * travel_steps
    return crew.capacity / max(cycle, 1.0)


def line_budget(crews: list[Crew], steps: int, travel_steps: float = 0.0) -> int:
    """Cells of line the crews can cut in ``steps`` steps, one round trip per load."""
    return int(sum(math.floor(crew_rate(c, travel_steps) * steps) for c in crews))


def arrival_steps(radius: int, spread_cells_per_step: float) -> float:
    """Steps until the p90 flame edge reaches the ring at ``radius``."""
    return radius / max(spread_cells_per_step, 1e-3)


def assess(
    radius: int, crews: list[Crew], spread: float, steps: int, travel_steps: float = 0.0,
) -> Feasibility:
    """Estimate whether a ring of ``radius`` can be lined before the fire arrives."""
    need = perimeter_cells(radius)
    budget = line_budget(crews, steps, travel_steps)
    rate = sum(crew_rate(c, travel_steps) for c in crews)
    line_steps = travel_steps + need / max(rate, 1e-6)
    arrive = arrival_steps(radius, spread)
    slack = arrive - line_steps
    feasible = slack > 0 and need <= budget
    if feasible:
        reason = (
            f"ring r={radius} needs {need} cells in {arrive:.0f} steps; "
            f"best case {line_steps:.0f} steps ({slack:.0f} spare)"
        )
    elif need > budget:
        reason = (
            f"ring r={radius} needs {need} cells; the crews can cut about {budget} "
            f"in {steps} steps even with no wasted travel"
        )
    else:
        reason = (
            f"ring r={radius} can be lined in {line_steps:.0f} steps at best, but the "
            f"fire arrives at step {arrive:.0f}"
        )
    return Feasibility(radius, need, arrive, line_steps, travel_steps, budget, slack,
                       feasible, reason)


def choose_radius(
    crews: list[Crew], spread: float, steps: int, travel_steps: float = 0.0,
    low: int = 5, high: int = 16,
) -> Feasibility:
    """Smallest feasible ring; if none is feasible, the one with the most slack."""
    options = [assess(r, crews, spread, steps, travel_steps) for r in range(low, high + 1)]
    good = [f for f in options if f.feasible]
    if good:
        return min(good, key=lambda f: f.perimeter)
    return max(options, key=lambda f: (f.slack_steps, -f.perimeter))
