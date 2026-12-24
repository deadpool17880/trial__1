"""Predicted fire arrival time per cell, in ten-minute steps.

The 60-minute model already gives P(a cell is affected within 30 and 60
minutes). This module turns the 30-minute probability into a median arrival
time with a constant-hazard assumption:

    lambda = -ln(1 - P30) / 3 steps,   t50 = ln(2) / lambda

A large P30 means an early arrival. The field keeps the model's wind and slope
dependence, so it is not a plain distance transform: cells downwind and uphill
arrive sooner than cells at the same distance upwind.

The estimate is a forecast, not truth. It uses only the current state, the
current weather and the frozen model weights.
"""

import numpy as np

CAP_STEPS = 99.0
MIN_HAZARD = 0.01


def arrival_field(p30: np.ndarray, burning: np.ndarray, cap: float = CAP_STEPS) -> np.ndarray:
    """Median steps until each cell is affected, capped where P30 is tiny."""
    p = np.clip(np.nan_to_num(p30, nan=0.0, posinf=0.0, neginf=0.0), 0.0, 0.98)
    hazard = -np.log1p(-p) / 3.0
    out = np.where(hazard > MIN_HAZARD, np.log(2.0) / np.maximum(hazard, MIN_HAZARD), cap)
    out[burning] = 0.0
    return np.clip(out, 0.0, cap)


def travel_steps(origin: tuple[int, int], rows: np.ndarray, cols: np.ndarray, speed: float) -> np.ndarray:
    """Straight-line driving time in steps at ``speed`` cells per step."""
    return np.hypot(rows - origin[0], cols - origin[1]) / max(float(speed), 1e-6)


def feasible_mask(
    arrival: np.ndarray, travel: np.ndarray, cut_steps: float, margin: float = 1.0
) -> np.ndarray:
    """Cells a crew can reach and line before the fire arrives, with a margin."""
    return arrival > travel + cut_steps + margin
