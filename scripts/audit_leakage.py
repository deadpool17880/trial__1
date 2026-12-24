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


def audit_scenario(name: str, lag: int = 2) -> list[str]:
    errors: list[str] = []
    feed = supplied_feed(name, lag)
    thermal = feed.thermal
    # Every packet must respect the minimum lag.
    if not ((thermal.available_step - thermal.event_step) >= lag).all():
        errors.append(f"{name}: a packet arrives sooner than the minimum lag")
    # available_step must be >= event_step.
    if not (thermal.available_step >= thermal.event_step).all():
        errors.append(f"{name}: available_step < event_step")
    all_steps = sorted(set(RUN_CHECKPOINTS) | set(FIT_STEPS) | set(HELD_STEPS))
    for step in all_steps:
        seen = feed.seen(step)
        if not (seen.available_step <= step).all():
            errors.append(f"{name}: seen({step}) contains a future packet")
        arrived = feed.arrived(step)
        if not (arrived.available_step == step).all():
            errors.append(f"{name}: arrived({step}) contains a non-current packet")
        # Re-running seen must not include packets arriving after step.
        if seen.available_step.max() > step if len(seen) else False:
            errors.append(f"{name}: leakage at step {step}")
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
