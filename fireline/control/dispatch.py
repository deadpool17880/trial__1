"""Regime-aware dispatch for the crew planner.

Instead of always taking the head-sector penalty, the planner picks a regime
from the feasibility verdict and the map state:

- ``containment``: a closable ring exists; cut the full perimeter.
- ``flank``: ring not closable, but flank/anchor lines can still slow spread.
- ``wui_triage``: closure infeasible and WUI/asset cells are at risk.
- ``intercept``: default head-sector cut ahead of the fire.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

REGIMES = ("containment", "flank", "intercept", "wui_triage")


@dataclass(frozen=True)
class RegimeDecision:
    regime: str
    reason: str


def wui_at_risk(wui: np.ndarray, burning: np.ndarray, radius: int = 6) -> bool:
    """True when a WUI/asset cell lies within ``radius`` of the flame."""
    if not (wui > 0).any() or not burning.any():
        return False
    rows, cols = np.nonzero(burning)
    wr, wc = np.nonzero(wui > 0)
    if not len(wr):
        return False
    # Chebyshev distance from any burning cell to any WUI cell.
    min_dist = min(
        max(abs(int(r) - int(wr[i])), abs(int(c) - int(wc[i])))
        for r, c in zip(rows, cols)
        for i in range(len(wr))
    ) if len(rows) and len(wr) else radius + 1
    return min_dist <= radius


NEAR_STATIC_SPREAD = 0.2
"""Spread rates at or below this (cells per step) count as near-static."""


def choose_regime(
    feasible: Any, wui_risk: bool = False, *args: Any,
    spread_rate: float | None = None, flank_available: bool = True, **kwargs: Any,
) -> RegimeDecision:
    """Pick the regime from the feasibility verdict and map state.

    ``feasible`` may be a :class:`feasibility.Feasibility` verdict or a bool.
    ``wui_risk`` says whether WUI/asset cells are at risk. ``spread_rate``
    (cells per step) gates the head-sector (intercept) plan: near-static fires
    fall back to flank suppression or WUI/asset protection instead of paying the
    head-sector penalty. Positional arguments are accepted for backwards
    compatibility: a number is read as ``spread_rate``, a bool as
    ``flank_available``.
    """
    # Resolve positional shorthand for backwards compatibility.
    for a in args:
        if isinstance(a, bool):
            flank_available = a
        elif isinstance(a, (int, float, np.integer, np.floating)):
            spread_rate = float(a)
    if "spread" in kwargs:
        spread_rate = kwargs["spread"]
    if "spread_rate" in kwargs:
        spread_rate = kwargs["spread_rate"]
    if "flank_available" in kwargs:
        flank_available = bool(kwargs["flank_available"])

    feasible_flag = bool(getattr(feasible, "feasible", False)) if feasible is not None else False
    if isinstance(feasible, bool):
        feasible_flag = feasible

    near_static = spread_rate is not None and float(spread_rate) <= NEAR_STATIC_SPREAD

    # Near-static fires: never take the head-sector penalty or a full ring, even
    # when the feasibility estimate calls the ring closable. Closure does not pay
    # off on a slow fire; direct/flank lines or asset triage do.
    if near_static:
        if wui_risk:
            return RegimeDecision("wui_triage", "near-static fire, WUI/asset cells at risk")
        if flank_available:
            return RegimeDecision("flank", "near-static fire, direct/flank lines")
        return RegimeDecision("wui_triage", "near-static fire, asset protection")

    if feasible_flag:
        return RegimeDecision("containment", "ring closable: full perimeter")
    if wui_risk:
        return RegimeDecision("wui_triage", "closure infeasible, WUI/asset cells at risk")
    if flank_available:
        return RegimeDecision("flank", "closure infeasible, flank/anchor lines")
    return RegimeDecision("intercept", "default head-sector cut")


def arc_span_for(regime: str, default: float = 30.0) -> float:
    """Arc span (degrees) for assign_arcs given the regime."""
    if regime == "containment":
        return 180.0
    if regime == "flank":
        return 90.0
    if regime == "wui_triage":
        return 60.0
    return default
