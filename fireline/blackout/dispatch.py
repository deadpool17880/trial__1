"""Turn a P60 grid into dispatch targets, and measure re-tasking between feeds.

The Blackout filter does not move crews itself. It changes what the incident
commander can see, so this module measures the effect that matters: which cells
would be defended first, and how much confidence changes when packets arrive later.
"""

import numpy as np


def targets(p60: np.ndarray, burnable: np.ndarray, share: float = 0.05) -> np.ndarray:
    """Boolean mask of the highest-risk ``share`` of burnable cells."""
    scores = np.where(burnable, p60, -np.inf)
    count = max(1, int(round(share * int(burnable.sum()))))
    flat = scores.ravel()
    picked = np.argpartition(flat, -count)[-count:]
    mask = np.zeros(flat.size, dtype=bool)
    mask[picked] = True
    return (mask & burnable.ravel()).reshape(burnable.shape)


def confidence(p60: np.ndarray, chosen: np.ndarray) -> float:
    """Mean P60 over the defended cells."""
    return float(p60[chosen].mean()) if chosen.any() else 0.0


def revision(
    old: np.ndarray, new: np.ndarray, burnable: np.ndarray, share: float = 0.05
) -> dict[str, float]:
    """Compare two P60 grids: confidence, target overlap and re-tasked cells."""
    first, second = targets(old, burnable, share), targets(new, burnable, share)
    union = int((first | second).sum())
    return {
        "confidence_first": confidence(old, first),
        "confidence_second": confidence(new, second),
        "confidence_change": confidence(new, second) - confidence(old, first),
        "target_share": share,
        "targets": int(second.sum()),
        "retasked_cells": int((second & ~first).sum()),
        "jaccard": float((first & second).sum() / union) if union else 1.0,
        "mean_abs_change": float(np.abs(new - old)[burnable].mean()),
    }
