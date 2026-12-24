"""Probabilities for every cell at every step, for our model and the baselines."""

import numpy as np

from ..footprint import footprint
from ..physics.terrain import Terrain
from .baselines import CAP, extrapolation_distance, persistence
from .filter import MEMBERS, TEMPER, ParticleFilter
from .packets import Feed
from .score import apply_logistic, fit_logistic, logit

# Calibrated model name -> (ensemble temper, or None for no ensemble; feature columns).
# Features are: 0 ensemble log-odds, 1 distance to recent hot cells, 2 already seen hot,
# 3 recent hot detections spread over their coarse footprint. "ours" uses 3, not 2.
# The extrapolation baseline is left on exact cells.
MODELS: dict[str, tuple[float | None, list[int]]] = {
    "ours": (TEMPER, [0, 1, 3]),
    "ensemble_only": (TEMPER, [0]),
    "no_sensor_ensemble": (0.0, [0]),
    "extrapolation": (None, [1, 2]),
}
HORIZONS = (3, 6)


def raw_features(
    terrain: Terrain, ignition: tuple[int, int], feed: Feed, likelihood: np.ndarray,
    seed: int, steps: tuple[int, ...], temper: float | None, members: int = MEMBERS,
) -> np.ndarray:
    """Array (steps, horizons, 64, 64, 4); step ``t`` uses packets arrived by ``t``.

    Only the requested ``steps`` are filled; the filter still updates at every step.
    """
    last_step = max(steps)
    out = np.zeros((last_step + 1, 2, 64, 64, 4), dtype=np.float32)
    particles = None if temper is None else ParticleFilter(
        terrain, ignition, feed, likelihood, temper, seed, members)
    for step in range(last_step + 1):
        if particles is not None and step:
            particles.update()
        if step not in steps:
            continue
        distance, seen_hot = extrapolation_distance(feed, step)
        out[step, ..., 1] = distance / CAP
        out[step, ..., 2] = seen_hot
        out[step, ..., 3] = np.minimum(footprint(seen_hot.astype(float), terrain), 1.0)
        if particles is not None:
            for h, p in enumerate(particles.forecast()):
                out[step, h, ..., 0] = logit(p)
    return out


def calibrate(
    features: dict[float | None, np.ndarray], truth: dict[int, dict[str, np.ndarray]],
    steps: tuple[int, ...],
) -> dict[str, list[np.ndarray]]:
    """Fit one logistic per model and horizon on the given checkpoints."""
    betas: dict[str, list[np.ndarray]] = {}
    for name, (temper, columns) in MODELS.items():
        betas[name] = []
        for h, horizon in enumerate(HORIZONS):
            x = np.concatenate([features[temper][t, h][truth[t]["burnable"]][:, columns]
                                for t in steps])
            y = np.concatenate([truth[t][f"new_affected_{horizon}"][truth[t]["burnable"]]
                                for t in steps])
            betas[name].append(fit_logistic(x.astype(float), y.astype(float)))
    return betas


def base_rates(
    truth: dict[int, dict[str, np.ndarray]], steps: tuple[int, ...],
) -> tuple[float, ...]:
    """Share of burnable cells newly affected on the fit steps, per horizon."""
    return tuple(
        float(np.mean(np.concatenate(
            [truth[t][f"new_affected_{h}"][truth[t]["burnable"]] for t in steps])))
        for h in HORIZONS
    )


def probabilities(
    features: dict[float | None, np.ndarray], betas: dict[str, list[np.ndarray]],
    burnable: np.ndarray, rates: tuple[float, ...],
) -> dict[str, np.ndarray]:
    """Arrays (steps, horizons, 64, 64), P60 >= P30, for models whose features exist."""
    out: dict[str, np.ndarray] = {}
    for name, (temper, columns) in MODELS.items():
        if temper not in features:
            continue
        x = features[temper]
        p = np.stack([apply_logistic(betas[name][h], x[:, h][..., columns]) for h in (0, 1)], 1)
        p[:, 1] = np.maximum(p[:, 0], p[:, 1])
        out[name] = (p * burnable).astype(np.float32)
    constant = np.array(rates, dtype=np.float32)[:, None, None] * burnable
    out["constant_rate"] = np.broadcast_to(constant, out["ours"].shape)
    still = np.stack(persistence())
    out["persistence"] = np.broadcast_to(still, out["ours"].shape)
    return out
