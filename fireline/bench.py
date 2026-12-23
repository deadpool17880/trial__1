"""``make bench``: none, naive and ours on identical seeds, plus a stress case."""

import argparse
import json
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from .control.runner import STRATEGIES, run
from .io.clean import cell_index, load_terrain
from .meta import run_stamp
from .models.features import box_mean
from .physics.config import SpreadConfig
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
    """Run every case and strategy."""
    out: dict = {"seeds": list(range(seed, seed + seeds)), "budget_hours": BUDGET_HOURS, "cases": {}}
    for name, (terrain, ignition, schedule) in cases().items():
        runs = {
            s: [run(Simulation(terrain, [ignition], k, schedule), s, budget_hours=BUDGET_HOURS)
                for k in out["seeds"]]
            for s in STRATEGIES
        }
        burned = {s: [r.burned_ha for r in v] for s, v in runs.items()}
        out["cases"][name] = {
            "ignition": list(ignition),
            "strategies": {
                s: {
                    "burned_ha": summary(burned[s]),
                    "contained_runs": sum(r.contained_min is not None for r in v),
                    "contain_min": [r.contained_min for r in v],
                    "crew_hours": float(np.mean([r.crew_hours for r in v])),
                    "cost": float(np.mean([r.cost for r in v])),
                    "distance_km": float(np.mean([r.distance_km for r in v])),
                }
                for s, v in runs.items()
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
            print(f"{s:6s} " + " ".join(f"{k} {x:.0f}" for k, x in b.items())
                  + f" | contained {v['contained_runs']} hrs {v['crew_hours']:.1f}"
                  + f" cost {v['cost']:.0f} km {v['distance_km']:.1f}")
        for s, t in case["ours_vs"].items():
            print(f"ours - {s}: {t['mean_diff_ha']:.0f} ha CI {np.round(t['ci95']).tolist()} "
                  f"p {t['p_value']:.5f} dz {t['cohen_dz']:.2f} better {t['seeds_ours_better']}")
    print(f"\nseconds {time.time() - start:.1f}")


if __name__ == "__main__":
    main()
