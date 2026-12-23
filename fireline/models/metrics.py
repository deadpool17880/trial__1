"""AUC, Brier and its reliability decomposition."""

import numpy as np


def auc(y: np.ndarray, p: np.ndarray) -> float:
    """Rank-based ROC-AUC with tied ranks averaged."""
    _, inverse, counts = np.unique(p, return_inverse=True, return_counts=True)
    ranks = (np.cumsum(counts) - (counts - 1) / 2)[inverse]
    positive = int(y.sum())
    total = ranks[y.astype(bool)].sum() - positive * (positive + 1) / 2
    return float(total / (positive * (len(y) - positive)))


def report(y: np.ndarray, p: np.ndarray) -> dict:
    """Scores plus a ten-bin reliability curve."""
    y = y.astype(float)
    bins = np.minimum((p * 10).astype(int), 9)
    curve, reliability, resolution = [], 0.0, 0.0
    for b in range(10):
        mask = bins == b
        if mask.any():
            share, mean_p, rate = mask.mean(), p[mask].mean(), y[mask].mean()
            reliability += share * (mean_p - rate) ** 2
            resolution += share * (rate - y.mean()) ** 2
            curve.append([float(mean_p), float(rate), int(mask.sum())])
    return {
        "n": len(y),
        "base_rate": float(y.mean()),
        "auc": auc(y, p),
        "brier": float(np.mean((p - y) ** 2)),
        "reliability": float(reliability),
        "resolution": float(resolution),
        "curve": curve,
    }
