"""``make bench``: none, naive and ours on identical seeds, plus a stress case."""

import argparse
import json
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from .control.feasibility import line_budget
from .control.crews import load_crews
from .control.runner import STRATEGIES, run
from .io.clean import cell_index, load_terrain
from .meta import run_stamp
from .models.features import box_mean
from .models.metrics import interval
from .physics.config import BENCH_STEPS, SpreadConfig
from .physics.engine import Simulation
from .physics.terrain import Terrain
from .physics.weather import ShiftSchedule, Weather

BUDGET_HOURS = 24.0


def canyon_cell(terrain: Terrain) -> tuple[int, int]:
    """The deepest burnable canyon cell in the upwind interior of the map."""
    relief = terrain.elevation - box_mean(terrain.elevation, 4)
    relief[terrain.barriers(SpreadConfig())] = np.inf
    inner = relief[24:48, 8:32]  # upwind interior, so the grid edge cannot clip the fire
    row, col = np.unravel_index(int(np.argmin(inner)), inner.shape)
    return int(row) + 24, int(col) + 8


def cases() -> dict[str, tuple[Terrain, tuple[int, int], ShiftSchedule]]:
    """The standard scenario and the stress scenario."""
    terrain = load_terrain({})
    dry = replace(terrain, fuel_moisture=terrain.fuel_moisture * 0.6)
    return {
        "standard": (terrain, cell_index("C2015"), ShiftSchedule()),
        "stress": (dry, canyon_cell(dry), ShiftSchedule(Weather(11.0, 270.0, 25.0))),
        # A full wind reversal at step 12: the head becomes a flank with no warning.
        "wind_shift_180": (terrain, cell_index("C2015"),
                           ShiftSchedule(Weather(6.0, 270.0, 45.0), shift_step=12,
                                         veer_deg=180.0, wind_gain_ms=3.0,
                                         humidity_drop_pct=15.0)),
    }


def summary(values: list[float]) -> dict[str, float]:
    """Distribution statistics."""
    a = np.array(values, dtype=float)
    return {
        "mean": float(a.mean()), "median": float(np.median(a)),
        "p10": float(np.percentile(a, 10)), "p90": float(np.percentile(a, 90)),
        "min": float(a.min()), "max": float(a.max()),
    }


def paired(ours: list[float], other: list[float], seed: int) -> dict[str, float]:
    """Paired difference (ours - other): sign-flip p, bootstrap 95% CI, Cohen's dz."""
    d = np.array(ours) - np.array(other)
    rng = np.random.default_rng(seed)
    flips = rng.choice([-1.0, 1.0], (20000, len(d)))
    p = (1 + int((np.abs((flips * d).mean(1)) >= abs(d.mean()) - 1e-12).sum())) / 20001
    boot = d[rng.integers(0, len(d), (20000, len(d)))].mean(1)
    spread = d.std(ddof=1)
    return {
        "mean_diff_ha": float(d.mean()),
        "ci95": [float(v) for v in np.percentile(boot, [2.5, 97.5])],
        "p_value": float(p),
        "cohen_dz": float(d.mean() / spread) if spread > 0 else 0.0,
        "seeds_ours_better": int((d < 0).sum()),
    }


def benchmark(seed: int, seeds: int = 30) -> dict:
    """Run every case and strategy on identical seeds (common random numbers)."""
    out: dict = {
        "seeds": list(range(seed, seed + seeds)),
        "budget_hours": BUDGET_HOURS,
        "protocol": "identical seed list for every strategy; same terrain, ignition and weather shift",
        "identical_seeds": True,
        "cases": {},
    }
    for name, (terrain, ignition, schedule) in cases().items():
        runs = {
            s: [run(Simulation(terrain, [ignition], k, schedule), s, budget_hours=BUDGET_HOURS)
                for k in out["seeds"]]
            for s in STRATEGIES
        }
        burned = {s: [r.burned_ha for r in v] for s, v in runs.items()}
        closed = {s: [r.contained_min for r in v if r.contained_min is not None]
                  for s, v in runs.items()}
        none_mean = float(np.mean(burned["none"]))
        none_priority = float(np.mean([r.priority_burned for r in runs["none"]]))
        strategies: dict = {}
        for s, v in runs.items():
            line_m = float(np.mean([r.line_m for r in v]))
            saved_ha = none_mean - float(np.mean(burned[s]))
            priority_burned = float(np.mean([r.priority_burned for r in v]))
            strategies[s] = {
                "burned_ha": summary(burned[s]),
                "burned_ha_ci95": interval(burned[s], seed=0),
                "per_seed_ha": [float(x) for x in burned[s]],
                "contained_runs": len(closed[s]),
                "median_contain_min": float(np.median(closed[s])) if closed[s] else None,
                "ring_held": float(np.mean([r.ring_held for r in v])),
                "contain_min": [r.contained_min for r in v],
                "crew_hours": float(np.mean([r.crew_hours for r in v])),
                "cost": float(np.mean([r.cost for r in v])),
                "distance_km": float(np.mean([r.distance_km for r in v])),
                "travel_m": float(np.mean([r.travel_m for r in v])),
                "line_m": line_m,
                "water_m": float(np.mean([r.water_m for r in v])),
                "refills": float(np.mean([r.refills for r in v])),
                "rotations": float(np.mean([r.rotations for r in v])),
                "units_used": float(np.mean([r.units_used for r in v])),
                "priority_burned": priority_burned,
                "priority_cells_saved": none_priority - priority_burned,
                "ha_saved_per_line_m": float(saved_ha / line_m) if line_m > 0 else 0.0,
                "ha_saved_per_100m_firebreak": (100.0 * saved_ha / line_m) if line_m > 0 else 0.0,
            }
        out["cases"][name] = {
            "ignition": list(ignition),
            "priority_cells": int(runs["none"][0].priority_cells),
            "strategies": strategies,
            "ring_feasibility": {
                "feasible_runs": sum(
                    1 for r in runs["ours"]
                    if r.feasibility is not None and r.feasibility["feasible"]),
                "example": runs["ours"][0].feasibility,
                "line_budget_cells": line_budget(load_crews(), BENCH_STEPS),
            },
            "ours_vs": {s: paired(burned["ours"], burned[s], seed) for s in ("none", "naive")},
        }
    return out


def main() -> None:
    """Run, save ``data/benchmark.json`` and print the table."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    start = time.time()
    result = benchmark(args.seed) | {"stamp": run_stamp()}
    Path("data/benchmark.json").write_text(json.dumps(result, indent=2))
    for name, case in result["cases"].items():
        print(f"\n{name} (ignition {tuple(case['ignition'])})")
        for s, v in case["strategies"].items():
            b = v["burned_ha"]
            closed = ("-" if v["median_contain_min"] is None
                      else f"{v['median_contain_min']:.0f}min")
            held = "-" if v["ring_held"] < 0 else f"{v['ring_held'] * 100:.0f}%"
            print(f"{s:6s} " + " ".join(f"{k} {x:.0f}" for k, x in b.items())
                  + f" | held {v['contained_runs']}/{len(result['seeds'])} at {closed}"
                  + f" ring {held}"
                  + f" hrs {v['crew_hours']:.1f} travel {v['travel_m'] / 1000:.1f} km"
                  + f" line {v['line_m']:.0f} m refills {v['refills']:.1f}"
                  + f" saved/100m {v['ha_saved_per_100m_firebreak']:.1f} ha"
                  + f" priority saved {v['priority_cells_saved']:.1f}"
                  + f" CI {v['burned_ha_ci95'][0]:.0f}-{v['burned_ha_ci95'][1]:.0f}")
        for s, t in case["ours_vs"].items():
            print(f"ours - {s}: {t['mean_diff_ha']:.0f} ha CI {np.round(t['ci95']).tolist()} "
                  f"p {t['p_value']:.5f} dz {t['cohen_dz']:.2f} better {t['seeds_ours_better']}")
    print(f"\nseconds {time.time() - start:.1f}")


if __name__ == "__main__":
    main()
