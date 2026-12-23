"""Brier, log loss, PR-AUC, WUI false alarms and logistic calibration."""

import numpy as np

EPS = 1e-3
ALARM = 0.5


def average_precision(y: np.ndarray, p: np.ndarray) -> float:
    """Area under the precision-recall step curve; tied scores are one threshold."""
    order = np.argsort(-p, kind="stable")
    y, p = y[order], p[order]
    ends = np.r_[np.nonzero(np.diff(p))[0], p.size - 1]
    hits = np.cumsum(y)[ends]
    if hits[-1] == 0:
        return float("nan")
    precision = hits / (ends + 1)
    return float((np.diff(np.r_[0, hits]) * precision).sum() / hits[-1])


def scores(y: np.ndarray, p: np.ndarray, wui: np.ndarray) -> dict[str, float]:
    """Metrics over pooled cells; probabilities are clipped for the log loss."""
    y = y.astype(float)
    q = np.clip(p, EPS, 1 - EPS)
    quiet = wui & (y == 0)
    return {
        "brier": float(np.mean((q - y) ** 2)),
        "log_loss": float(-np.mean(y * np.log(q) + (1 - y) * np.log(1 - q))),
        "pr_auc": average_precision(y, q),
        "wui_false_alarm_rate": float((p[quiet] >= ALARM).mean()) if quiet.any() else float("nan"),
        "n": int(y.size),
        "positives": int(y.sum()),
        "wui_quiet_cells": int(quiet.sum()),
    }


def logit(p: np.ndarray) -> np.ndarray:
    """Log-odds of a clipped probability."""
    q = np.clip(p, EPS, 1 - EPS)
    return np.log(q / (1 - q))


def fit_logistic(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Weights (one per column of ``x``, then the intercept) by damped Newton steps."""
    design = np.column_stack([x, np.ones(len(x))])
    beta = np.zeros(design.shape[1])
    ridge = 1e-3 * np.eye(design.shape[1])
    for _ in range(60):
        p = 1 / (1 + np.exp(-np.clip(design @ beta, -30, 30)))
        gradient = design.T @ (p - y) + ridge @ beta
        hessian = (design * (p * (1 - p))[:, None]).T @ design + ridge
        beta -= np.clip(np.linalg.solve(hessian, gradient), -2, 2)
    return beta


def apply_logistic(beta: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Probability for feature rows ``x`` (last axis is the feature)."""
    return 1 / (1 + np.exp(-np.clip(x @ beta[:-1] + beta[-1], -30, 30)))
