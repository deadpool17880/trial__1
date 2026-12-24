"""AUC, Brier and its reliability decomposition."""

import numpy as np


def auc(y: np.ndarray, p: np.ndarray) -> float:
    """Rank-based ROC-AUC with tied ranks averaged."""
    _, inverse, counts = np.unique(p, return_inverse=True, return_counts=True)
    ranks = (np.cumsum(counts) - (counts - 1) / 2)[inverse]
    positive = int(y.sum())
    total = ranks[y.astype(bool)].sum() - positive * (positive + 1) / 2
    return float(total / (positive * (len(y) - positive)))


def ece(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    """Expected calibration error: bin share times |mean forecast - observed rate|."""
    y = y.astype(float)
    index = np.minimum((p * bins).astype(int), bins - 1)
    total = 0.0
    for b in range(bins):
        mask = index == b
        if mask.any():
            total += mask.mean() * abs(float(p[mask].mean() - y[mask].mean()))
    return float(total)


def pr_auc(y: np.ndarray, p: np.ndarray) -> float:
    """Average precision: area under the precision-recall curve, step-wise."""
    y = y.astype(bool)
    order = np.argsort(-p, kind="stable")
    y = y[order]
    if not y.any():
        return 0.0
    hits = np.cumsum(y)
    precision = hits / np.arange(1, len(y) + 1)
    return float((precision * y).sum() / y.sum())


def confusion(y: np.ndarray, p: np.ndarray, threshold: float = 0.5) -> dict[str, float]:
    """Precision, recall, F1 and the four counts at one probability threshold."""
    y = y.astype(bool)
    hit = p >= threshold
    tp = int((hit & y).sum())
    fp = int((hit & ~y).sum())
    fn = int((~hit & y).sum())
    tn = int((~hit & ~y).sum())
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    return {
        "threshold": float(threshold),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": precision, "recall": recall,
        "f1": 2 * precision * recall / max(1e-12, precision + recall),
    }


def bss(y: np.ndarray, p: np.ndarray) -> float:
    """Brier skill score against the climatology forecast (the base rate)."""
    y = y.astype(float)
    base = y.mean() * (1 - y.mean())
    if base <= 0:
        return 0.0
    return float(1.0 - np.mean((p - y) ** 2) / base)


def false_alarm_rate(y: np.ndarray, p: np.ndarray, threshold: float = 0.5) -> float:
    """Share of negative cells that the model flags at or above ``threshold``."""
    y = y.astype(bool)
    quiet = ~y
    if not quiet.any():
        return 0.0
    return float((p[quiet] >= threshold).mean())


def interval(values, seed: int = 0, draws: int = 2000) -> list[float]:
    """95% percentile bootstrap interval of the mean of ``values``."""
    a = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    boot = a[rng.integers(0, len(a), (draws, len(a)))].mean(axis=1)
    return [float(v) for v in np.percentile(boot, [2.5, 97.5])]


def paired_intervals(
    y: np.ndarray, p: np.ndarray, q: np.ndarray, seed: int = 0,
    draws: int = 1000, sample: int = 8000,
) -> dict:
    """95% bootstrap intervals for AUC and Brier, and for the paired gaps against ``q``.

    Each draw resamples ``min(n, sample)`` cells, so a 74 500-cell regime stays fast.
    A positive Brier gain means ``p`` has the lower Brier. Resamples with only one
    class are dropped, because AUC is undefined there.
    """
    y = y.astype(float)
    p, q = np.asarray(p, dtype=float), np.asarray(q, dtype=float)
    rng = np.random.default_rng(seed)
    size = min(len(y), sample)
    rows = []
    for _ in range(draws):
        i = rng.integers(0, len(y), size)
        yy = y[i]
        if 0 < yy.sum() < len(yy):
            rows.append((auc(yy, p[i]), float(np.mean((p[i] - yy) ** 2)),
                         auc(yy, q[i]), float(np.mean((q[i] - yy) ** 2))))
    a = np.array(rows)

    def ci(column: np.ndarray) -> list[float]:
        return [float(v) for v in np.percentile(column, [2.5, 97.5])]

    return {
        "draws": len(a),
        "auc_ci95": ci(a[:, 0]),
        "brier_ci95": ci(a[:, 1]),
        "auc_gain_ci95": ci(a[:, 0] - a[:, 2]),
        "brier_gain_ci95": ci(a[:, 3] - a[:, 1]),
    }


def report(y: np.ndarray, p: np.ndarray) -> dict:
    """Scores plus a ten-bin reliability curve and its ECE."""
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
        "pr_auc": pr_auc(y, p),
        "brier": float(np.mean((p - y) ** 2)),
        "bss": bss(y, p),
        "far": false_alarm_rate(y, p),
        "ece": ece(y, p),
        "confusion": confusion(y, p),
        "reliability": float(reliability),
        "resolution": float(resolution),
        "curve": curve,
    }
