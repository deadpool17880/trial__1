"""``make boundary``: how fast must the fire be for six units to close a ring?

The benchmark fire is never contained. This sweep changes one physical constant
(the spread rate) and nothing else, so it shows where containment changes from
impossible to possible under the supplied resources.
"""

import argparse
import json
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from .control.crews import load_crews
from .control.feasibility import line_budget
from .control.runner import STRATEGIES, run
from .io.clean import cell_index, load_terrain
from .meta import run_stamp
from .physics.config import BENCH_STEPS, SpreadConfig
from .physics.engine import Simulation
from .physics.weather import ShiftSchedule

BUDGET_HOURS = 24.0
RATES = (0.10, 0.20, 0.30, 0.40, 0.55, 0.80)


def spread_rate(terrain, ignition, seed: int, rate: float) -> float:
    """Observed p90 spread in cells per step with no crews, at ``rate``."""
    sim = Simulation(terrain, [ignition], seed, ShiftSchedule(), SpreadConfig(base_rate=rate))
    origin = np.array(ignition)
    reach = 0.0
    for _ in range(BENCH_STEPS):
        sim.step()
        flame = np.argwhere(sim.state > 0)
        if len(flame):
            reach = max(reach, float(np.percentile(np.abs(flame - origin).max(axis=1), 90)))
    return max(0.0, (reach + 1) / BENCH_STEPS)


def sweep(seeds: int = 10, seed: int = 42, rates: tuple[float, ...] = RATES) -> dict:
    """Run every strategy at every spread rate on the same seeds."""
    terrain = load_terrain({})
    ignition = cell_index("C2015")
    schedule = ShiftSchedule()
    out: dict = {
        "seeds": list(range(seed, seed + seeds)),
        "steps": BENCH_STEPS,
        "budget_hours": BUDGET_HOURS,
        "fixed": "standard terrain, ignition and weather; only base_rate changes",
        "rates": {},
    }
    for rate in rates:
        config = SpreadConfig(base_rate=rate)
        sims = {s: [] for s in STRATEGIES}
        for k in range(seed, seed + seeds):
            for s in STRATEGIES:
                sims[s].append(run(Simulation(terrain, [ignition], k, schedule, config),
                                   s, budget_hours=BUDGET_HOURS))
        row: dict = {
            "spread_cells_per_step": round(
                float(np.mean([spread_rate(terrain, ignition, k, rate)
                               for k in range(seed, seed + seeds)])), 3),
            "line_budget_cells": line_budget(load_crews(), BENCH_STEPS),
            "strategies": {},
        }
        for s, runs in sims.items():
            closed = [r.contained_min for r in runs if r.contained_min is not None]
            row["strategies"][s] = {
                "burned_ha": float(np.mean([r.burned_ha for r in runs])),
                "burned_ha_ci95": _ci([r.burned_ha for r in runs], seed=0),
                "contained_runs": len(closed),
                "line_contained_runs": sum(
                    1 for r in runs if r.contained_min is not None and r.line_m > 0),
                "median_contain_min": float(np.median(closed)) if closed else None,
                "line_m": float(np.mean([r.line_m for r in runs])),
                "crew_hours": float(np.mean([r.crew_hours for r in runs])),
                "travel_km": float(np.mean([r.distance_km for r in runs])),
                "ring_feasible": bool(
                    runs[0].feasibility and runs[0].feasibility["feasible"]),
                "ring_slack_steps": (runs[0].feasibility or {}).get("slack_steps"),
                "ring_perimeter_cells": (runs[0].feasibility or {}).get("perimeter_cells"),
            }
        out["rates"][f"{rate:.2f}"] = row
    return out | {"stamp": run_stamp()}


def _ci(values: list[float], seed: int = 0) -> list[float]:
    """Bootstrap 95% interval of the mean."""
    from .models.metrics import interval

    return interval(values, seed=seed)


def first_contained(result: dict) -> float | None:
    """Lowest spread rate where a built line holds the fire.

    A fire that burns itself out is contained by the engine's definition, but it
    is not a suppression success, so a run with no line does not count here.
    """
    for rate, row in result["rates"].items():
        if row["strategies"]["ours"].get("line_contained_runs", 0) > 0:
            return float(rate)
    return None


def main() -> None:
    """Run the sweep, save ``data/containment_boundary.json`` and print the table."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--seeds", type=int, default=10)
    args = parser.parse_args()
    start = time.time()
    result = sweep(args.seeds, args.seed)
    Path("data/containment_boundary.json").write_text(json.dumps(result, indent=2))
    print(f"{'rate':>5} {'cells/step':>10} {'plan':>6} {'burned':>7} {'CI':>14} "
          f"{'held':>7} {'closed':>7} {'line m':>7} {'slack':>6} {'ring':>5}")
    for rate, row in result["rates"].items():
        for name, s in row["strategies"].items():
            ci = f"{s['burned_ha_ci95'][0]:.0f}-{s['burned_ha_ci95'][1]:.0f}"
            closed = "-" if s["median_contain_min"] is None else f"{s['median_contain_min']:.0f}m"
            held = s["line_contained_runs"] if "line_contained_runs" in s else s["contained_runs"]
            slack = "-" if s["ring_slack_steps"] is None else f"{s['ring_slack_steps']:.0f}"
            ring = "-" if s["ring_perimeter_cells"] is None else str(s["ring_perimeter_cells"])
            print(f"{rate:>5} {row['spread_cells_per_step']:>10.2f} {name:>6} "
                  f"{s['burned_ha']:>7.0f} {ci:>14} "
                  f"{held:>3}/{len(result['seeds']):<3} {closed:>7} "
                  f"{s['line_m']:>7.0f} {slack:>6} {ring:>5}")
    print(f"\nfirst rate with a contained run: {first_contained(result)}")
    print(f"seconds {time.time() - start:.1f}")


if __name__ == "__main__":
    main()
