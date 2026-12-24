"""Automated leakage / checkpoint audit for blackout sensor packets.

Checks that no packet is visible before its availability time and that every
checkpoint only uses packets with available_step <= checkpoint. Exits non-zero
on any violation.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fireline.blackout.packets import Feed, supplied_feed
from fireline.io.calibrate import FIT_STEPS, HELD_STEPS
from fireline.blackout.run import CHECKPOINTS as RUN_CHECKPOINTS
from fireline.physics.config import GRID

RAW = ROOT / "data" / "raw"
GRID_CELLS = {f"C{i:04d}" for i in range(GRID * GRID)}


def _truth_errors(name: str) -> list[str]:
    errors: list[str] = []
    if name != "CAL01":
        return errors
    path = RAW / "calibration_truth.csv"
    if not path.exists():
        return errors
    truth = pd.read_csv(path)
    # Duplicate measurement key.
    if truth.duplicated(["scenario_id", "cutoff_step", "cell_id"]).any():
        errors.append(f"{name}: duplicate (scenario_id, cutoff_step, cell_id) measurement key")
    # Out-of-bounds grid targets.
    if not set(truth.cell_id.astype(str)) <= GRID_CELLS:
        errors.append(f"{name}: cell_id outside the 64 x 64 grid")
    # Checkpoint targets must be known checkpoints.
    if not set(truth.cutoff_step.unique()) <= set(RUN_CHECKPOINTS):
        errors.append(f"{name}: cutoff_step outside the checkpoint set")
    # Horizon flags must be binary (active burning, cumulative affected, newly affected).
    flags = ["burning_now", "affected_now", "new_affected_3", "new_affected_6", "burnable"]
    if not set(pd.unique(truth[flags].to_numpy().ravel())) <= {0, 1}:
        errors.append(f"{name}: horizon targets outside 0/1")
    # Logical containment: burning implies affected.
    if ((truth.burning_now == 1) & (truth.affected_now == 0)).any():
        errors.append(f"{name}: a burning cell is not marked affected")
    # A cell marked newly affected within 6/3 steps is not affected now.
    if ((truth.new_affected_6 == 1) & (truth.affected_now == 1)).any():
        errors.append(f"{name}: a newly affected cell (6-step) is also marked affected now")
    if ((truth.new_affected_3 == 1) & (truth.affected_now == 1)).any():
        errors.append(f"{name}: a newly affected cell (3-step) is also marked affected now")
    # A 3-step newly affected cell is also 6-step newly affected.
    if ((truth.new_affected_3 == 1) & (truth.new_affected_6 == 0)).any():
        errors.append(f"{name}: a 3-step newly affected cell is not marked 6-step")
    return errors


def audit_scenario(name: str, lag: int = 2) -> list[str]:
    errors: list[str] = []
    feed = supplied_feed(name, lag)
    thermal = feed.thermal
    weather = feed.weather
    # Every packet must respect the minimum lag.
    if not ((thermal.available_step - thermal.event_step) >= lag).all():
        errors.append(f"{name}: a packet arrives sooner than the minimum lag")
    if not ((weather.available_step - weather.event_step) >= lag).all():
        errors.append(f"{name}: a weather packet arrives sooner than the minimum lag")
    # available_step must be >= event_step.
    if not (thermal.available_step >= thermal.event_step).all():
        errors.append(f"{name}: available_step < event_step")
    if not (weather.available_step >= weather.event_step).all():
        errors.append(f"{name}: weather available_step < event_step")
    # Grid bounds for thermal packets.
    if not set(thermal.cell_id.astype(str)) <= GRID_CELLS:
        errors.append(f"{name}: thermal cell_id outside the 64 x 64 grid")
    all_steps = sorted(set(RUN_CHECKPOINTS) | set(FIT_STEPS) | set(HELD_STEPS))
    for step in all_steps:
        seen = feed.seen(step)
        if len(seen):
            if not (seen.available_step <= step).all():
                errors.append(f"{name}: seen({step}) contains a future packet")
            if (seen.available_step > step).any():
                errors.append(f"{name}: available_step > checkpoint at step {step}")
        arrived = feed.arrived(step)
        if len(arrived) and not (arrived.available_step == step).all():
            errors.append(f"{name}: arrived({step}) contains a non-current packet")
        if len(seen) and seen.available_step.max() > step:
            errors.append(f"{name}: leakage at step {step}")
    errors.extend(_truth_errors(name))
    return errors


def main() -> int:
    scenarios = ("CAL01", "BLIND01", "BLIND02")
    all_errors: list[str] = []
    for name in scenarios:
        errs = audit_scenario(name)
        status = "OK" if not errs else "FAIL"
        print(f"{name}: {status}")
        for e in errs:
            print(f"  - {e}")
        all_errors.extend(errs)
    if all_errors:
        print(f"\n{len(all_errors)} violation(s) found")
        return 1
    print("\nLeakage audit passed for all scenarios.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
