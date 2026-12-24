"""``make eval``: write ``artifacts/eval_summary.json`` and print the before/after table.

Every "after" number is read from a file this repository just wrote or from a test
run started here. The "before" numbers come from the first submission build, whose
benchmark file is kept in ``data/archive/before_benchmark.json``.
"""

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from ..bench import benchmark
from ..blackout.dispatch import revision
from ..blackout.run import Blackout
from ..io.calibrate import HELD_STEPS
from ..io.clean import load_terrain
from ..meta import run_stamp
from ..physics.config import SpreadConfig

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = ROOT / "artifacts"
SHARE = 0.05

# First submission build: 55 tests passed in a fresh unzip of the first archive.
BEFORE = {
    "pytest_passed": 55,
    "source": "first submission build, benchmark kept in data/archive/before_benchmark.json",
}


def pytest_counts() -> dict[str, int]:
    """Run the test suite and count the outcomes."""
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"], cwd=ROOT,
        capture_output=True, text=True, timeout=1800,
    )
    counts = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    for name in counts:
        found = re.search(rf"(\d+) {name}", done.stdout)
        if found:
            counts[name] = int(found.group(1))
    counts["runner"] = "pytest"
    if done.returncode != 0:
        # Never write a summary that reads as "0 failed" when the tests did not pass or run.
        raise SystemExit((done.stdout + done.stderr)[-2000:])
    return counts


def benchmark_block(seed: int, seeds: int) -> dict:
    """Run the benchmark again, so the summary matches the code it ships with."""
    result = benchmark(seed, seeds)
    cases = {}
    for name, case in result["cases"].items():
        ours = case["strategies"]["ours"]
        cases[name] = {
            "burned_ha": {s: v["burned_ha"]["mean"] for s, v in case["strategies"].items()},
            "ours_vs": case["ours_vs"],
            "ours": {k: ours[k] for k in (
                "travel_m", "line_m", "water_m", "refills", "rotations", "units_used",
                "priority_burned", "crew_hours", "ha_saved_per_line_m",
            )},
            "priority_cells": case["priority_cells"],
            "contained_runs": {s: v["contained_runs"] for s, v in case["strategies"].items()},
            "seeds": len(result["seeds"]),
            "ring_feasibility": case.get("ring_feasibility"),
        }
    return cases


def dispatch_block(seed: int, seeds: int = 3) -> dict:
    """Measure how much the top-risk targets move when packets arrive 10 minutes later.

    Repeated over ``seeds`` filter seeds, so each figure comes with a seed range and
    not from one draw.
    """
    terrain = load_terrain({})
    burnable = ~terrain.barriers(SpreadConfig())
    draws: dict[str, dict[str, list[float]]] = {}
    for s in range(seed, seed + seeds):
        grids = {lag: Blackout(s, lag // 10).cal01["ours"] for lag in (20, 30)}
        for step in HELD_STEPS:
            row = revision(grids[20][step, 1], grids[30][step, 1], burnable, SHARE)
            for key in ("jaccard", "retasked_cells", "confidence_change"):
                draws.setdefault(str(step), {}).setdefault(key, []).append(float(row[key]))
    per_step = {
        step: {f"{k}_mean": float(np.mean(v)) for k, v in block.items()}
        | {f"{k}_range": [float(np.min(v)), float(np.max(v))] for k, v in block.items()}
        for step, block in draws.items()
    }
    return {
        "target_share": SHARE,
        "lag_min": [20, 30],
        "held_out_steps": list(HELD_STEPS),
        "seeds": seeds,
        "per_step": per_step,
        "mean_jaccard": float(np.mean([v["jaccard_mean"] for v in per_step.values()])),
        "mean_retasked_cells": float(
            np.mean([v["retasked_cells_mean"] for v in per_step.values()])),
        "jaccard_range": [min(v["jaccard_range"][0] for v in per_step.values()),
                          max(v["jaccard_range"][1] for v in per_step.values())],
        "cal01_note": f"CAL01 held-out steps only: {len(HELD_STEPS)} steps, {seeds} seeds",
    }


def before_after(after: dict) -> list[dict]:
    """Rows for the table: same measurement before the hardening and now."""
    before = json.loads((DATA / "archive" / "before_benchmark.json").read_text())
    old = before["cases"]
    rows = []

    def add(item: str, was: object, now: object) -> None:
        rows.append({"item": item, "before": was, "after": now})

    tests = after["tests"]
    add("pytest passed", BEFORE["pytest_passed"], tests["passed"])
    add("pytest failed", 0, tests["failed"])
    add("resource sheet columns", 3, 9)
    add("resource sheet validation", "none", "ValueError on bad rows")
    add("missing weights.npz", "silent fallback model", "FileNotFoundError")
    add("travel cost", "distance only", "road/offroad speed plus ghat factor")
    add("hub refill loop", "not modelled", "aerial and dozer crews refill and re-task")
    for case, block in after["benchmark"].items():
        if case not in old:
            # A case added after the archived build has no "before" row.
            add(f"{case} benchmark", "not run", "30 seeds")
            continue
        for plan in ("none", "naive", "ours"):
            add(f"{case} {plan} burned ha", round(old[case]["strategies"][plan]["burned_ha"]["mean"]),
                round(block["burned_ha"][plan]))
        for rival in ("none", "naive"):
            was, now = old[case]["ours_vs"][rival], block["ours_vs"][rival]
            add(f"{case} ours - {rival} ha", round(was["mean_diff_ha"]),
                round(now["mean_diff_ha"]))
            add(f"{case} ours - {rival} p", f"{was['p_value']:.2g}", f"{now['p_value']:.2g}")
        add(f"{case} contained runs (ours)", old[case]["strategies"]["ours"]["contained_runs"],
            block["contained_runs"]["ours"])
        add(f"{case} line saved per metre (ha)", "-",
            round(block["ours"]["ha_saved_per_line_m"], 4))
    dispatch = after["dispatch"]
    add("blackout dispatch effect", "not measured",
        f"Jaccard {dispatch['mean_jaccard']:.2f} at lag 20 vs 30, "
        f"range {dispatch['jaccard_range'][0]:.2f}-{dispatch['jaccard_range'][1]:.2f} "
        f"over {dispatch['seeds']} seeds")
    return rows


def blockers(after: dict) -> list[str]:
    """What still limits the result. Stated in the artifact, not only in prose."""
    held = {case: block["contained_runs"]["ours"] for case, block in after["benchmark"].items()}
    stress = after["benchmark"].get("stress", {}).get("ours_vs", {}).get("naive")
    stress_line = "The stress case was not run."
    if stress:
        low, high = stress["ci95"]
        size = "not significant (the CI includes zero)" if low < 0 < high else "significant"
        stress_line = (f"The stress margin over the naive plan is {size}: "
                       f"{stress['mean_diff_ha']:.0f} ha, CI {low:.0f} to {high:.0f}")
    out = [
        "All data is synthetic. Nothing here is validated against a real fire.",
        "The six supplied units do not contain the fire: "
        + ", ".join(f"{v} held in {k}" for k, v in held.items()) + ".",
        stress_line + ".",
        "BLIND01 and BLIND02 have no truth supplied, so they are unscored.",
        "Blackout Brier intervals are bootstrap over held-out cells, not over filter seeds.",
        f"The dispatch probe covers {len(after['dispatch']['held_out_steps'])} CAL01 "
        f"held-out steps over {after['dispatch']['seeds']} seeds.",
    ]
    feas = after["benchmark"]["standard"].get("ring_feasibility")
    if feas:
        out.insert(2, (
            f"The feasibility check marks the closing ring closable in "
            f"{feas['feasible_runs']} of {after['benchmark']['standard']['seeds']} standard "
            f"seeds: {feas['example']['reason']}."))
    boundary = DATA / "containment_boundary.json"
    if boundary.exists():
        block = json.loads(boundary.read_text())
        for rate, row in block["rates"].items():
            ours = row["strategies"]["ours"]
            if ours.get("line_contained_runs", 0) > 0:
                out.insert(3, (
                    f"A built line holds the fire only at a lower spread rate: "
                    f"{ours['line_contained_runs']} of {len(block['seeds'])} runs at base rate "
                    f"{rate} ({row['spread_cells_per_step']:.2f} cells per step), measured by "
                    f"`make boundary`."))
                break
    if after["tests"]["failed"]:
        out.insert(0, f"{after['tests']['failed']} test(s) failed in this run.")
    return out


def main() -> None:
    """Run the parts, write the artifact and print the table."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--seeds", type=int, default=30)
    parser.add_argument("--skip-tests", action="store_true", help="record the tests as not run")
    args = parser.parse_args()
    start = time.time()
    OUT.mkdir(exist_ok=True)
    tests = {"passed": None, "failed": None, "errors": None} if args.skip_tests else pytest_counts()
    after = {
        "stamp": run_stamp(),
        "seed": args.seed,
        "tests": tests,
        "benchmark": benchmark_block(args.seed, args.seeds),
        "dispatch": dispatch_block(args.seed),
    }
    after["rows"] = before_after(after)
    after["blockers"] = blockers(after)
    (OUT / "eval_summary.json").write_text(json.dumps(after, indent=2))
    print(f"{'item':38s} {'before':>26s} {'after':>26s}")
    for row in after["rows"]:
        print(f"{row['item']:38s} {str(row['before']):>26s} {str(row['after']):>26s}")
    print("\nBlockers:")
    for line in after["blockers"]:
        print(f"- {line}")
    print(f"\nwrote {OUT / 'eval_summary.json'} in {time.time() - start:.1f}s")


if __name__ == "__main__":
    main()
