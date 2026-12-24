"""JSON payloads for the UI. Every headline number is read from the CLI's files."""

import json
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..bench import BUDGET_HOURS, cases
from ..control.runner import STRATEGIES, run
from ..io.layers import synthetic_roads, synthetic_wui
from ..meta import run_stamp
from ..models.forecast import new_spread
from ..models.net import load
from ..physics.engine import Simulation
from ..physics.weather import Weather

DATA = Path(__file__).resolve().parents[2] / "data"


def read(name: str) -> dict:
    """One report written by a make target."""
    return json.loads((DATA / f"{name}.json").read_text())


@lru_cache(maxsize=8)
def replay(case: str, seed: int) -> dict:
    """Frames and decisions of all three strategies on one seed."""
    terrain, ignition, schedule = cases()[case]
    out: dict = {"shift_step": schedule.shift_step, "strategies": {}}
    for name in STRATEGIES:
        sim = Simulation(terrain, [ignition], seed, schedule)
        frames: list[str] = []

        def keep(s: Simulation) -> None:
            grid = s.state.copy()
            grid[s.line] = 3
            grid[(s.wet > 0) & (s.state == 0)] = 4
            frames.append("".join(map(str, grid.ravel())))

        keep(sim)
        result = run(sim, name, budget_hours=BUDGET_HOURS, on_step=keep)
        out["strategies"][name] = {
            "frames": frames, "burned_ha": result.burned_ha,
            "decisions": [asdict(d) for d in result.decisions],
            "spots": [asdict(s) for s in sim.spot_log],
        }
    return out


def forecast(case: str, seed: int, strategy: str, step: int) -> dict:
    """P30/P60 percent, plus low and high under perturbed wind (not a confidence interval)."""
    terrain, _, schedule = cases()[case]
    frame = replay(case, seed)["strategies"][strategy]["frames"][step]
    state = np.array([int(c) for c in frame]).reshape(64, 64)
    w = schedule.at(step)
    winds = [w] + [Weather(max(0.0, w.wind_ms + dv), (w.wind_from_deg + da) % 360,
                           w.humidity_pct) for dv in (-2, 2) for da in (-20, 20)]
    params, config = load(), Simulation(terrain, [], seed).config
    runs = np.array([new_spread(params, terrain, np.where(state > 2, 2, state), v, config)
                     for v in winds])
    pick = {"mid": runs[0], "low": runs.min(0), "high": runs.max(0)}
    return {f"{k}{m}": np.rint(v[i] * 100).astype(int).ravel().tolist()
            for k, v in pick.items() for i, m in enumerate((30, 60))}


def blind(sector: str, step: int) -> dict:
    """Saved Blackout probabilities, with the seed range if ``make band`` has run."""
    def grid(z: np.lib.npyio.NpzFile, key: str) -> list[int]:
        return np.rint(z[key][step] * 100).astype(int).ravel().tolist()

    with np.load(DATA / "blackout" / f"{sector}.npz") as z:
        out = {f"mid{m}": grid(z, f"p{m}") for m in (30, 60)}
    band = DATA / "blackout" / f"{sector}_band.npz"
    if band.exists():
        with np.load(band) as z:
            out |= {k: grid(z, k) for k in ("low30", "low60", "high30", "high60")}
    return out


def summary() -> dict:
    """Map layers, benchmark table rows (formatted as the CLI does) and model scores."""
    terrain = cases()["standard"][0]
    bench = read("benchmark")
    table = {
        case: [[s, *(f"{v['burned_ha'][k]:.0f}" for k in ("mean", "median", "p10", "p90")),
                f"{v['contained_runs']}/{len(bench['seeds'])}",
                "-" if v["median_contain_min"] is None else f"{v['median_contain_min']:.0f}",
                f"{v['crew_hours']:.1f}",
                f"{v['travel_m'] / 1000:.1f}",
                f"{v['line_m']:.0f}",
                f"{v['refills']:.1f}"]
               for s, v in c["strategies"].items()]
        for case, c in bench["cases"].items()
    }
    return {
        "elevation": terrain.elevation.ravel().round().tolist(),
        "cover": terrain.land_cover.ravel().tolist(),
        "roads": synthetic_roads().ravel().tolist(),
        "wui": synthetic_wui().ravel().tolist(),
        "table": table,
        "tests": {c: v["ours_vs"] for c, v in bench["cases"].items()},
        "feasibility": {c: v.get("ring_feasibility") for c, v in bench["cases"].items()},
        "ignition": read("ignition_risk"),
        "blackout": read("blackout_report"),
        "blackout_lag": {str(lag): read(f"blackout_report_lag{lag}")
                         for lag in (30, 40)
                         if (DATA / f"blackout_report_lag{lag}.json").exists()},
        "model": read("model_report")["regimes"],
    }


def ignition() -> dict:
    """Ignition-risk map, its validation and the top cells."""
    return read("ignition_risk")


def brief(case: str, seed: int) -> dict:
    """The exportable incident brief."""
    bench = read("benchmark")
    ours = replay(case, seed)["strategies"]["ours"]
    return {
        "case": case, "replay_seed": seed, "benchmark_seeds": bench["seeds"],
        "metrics": bench["cases"][case], "reasons": ours["decisions"],
        "versions": run_stamp(), "benchmark_versions": bench["stamp"],
        "caveats": [
            "Supplied data is synthetic benchmark data; roads and homes were added by us.",
            "Containment is claimed only where contained_runs is above zero in the metrics.",
            "Stress case: our planner is not better than attacking the nearest flame.",
            "BLIND01/02 have no truth and are not scored.",
        ],
    }
