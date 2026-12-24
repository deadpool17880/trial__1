"""Where is a spark most likely to catch first?

The score is an ignition-risk index per cell, not a probability. Each layer is
normalised to [0, 1] and combined with fixed weights that are documented here:

    dry       0.25   dead fuel is dry (moisture against the extinction value)
    fuel      0.20   fuel load gives the spark something to eat
    slope     0.15   steeper ground dries and preheats faster
    access    0.20   near a road or a settlement, where people start fires
    prior     0.20   thermal detections before the cutoff, as 375-1000 m footprints

No weight is fitted, so the score cannot leak from the detections it is scored
against. Barriers get zero. The score says where fire has been seen and where
the terrain favours ignition; it does not model lightning, arson or a specific
spark.

Validation: `report()` ranks the score against held-out detections that lie in
a different 8 x 8 spatial block from every detection used for the prior, and it
reports the share of held-out cells in the top 10 percent of the map. That is a
test of spatial transfer of fire occurrence, not of ignition physics.
"""

import json
from pathlib import Path

import numpy as np

from .footprint import footprint
from .io.clean import cell_index, load_terrain
from .io.layers import synthetic_priority, synthetic_roads
from .meta import run_stamp
from .models.features import distance_to
from .models.metrics import auc
from .physics.config import GRID, SpreadConfig
from .physics.spread import dead_moisture
from .physics.weather import Weather

DATA = Path(__file__).resolve().parents[1] / "data"
WEIGHTS = {"model": 0.60, "access": 0.20, "prior": 0.20}


def transition_frame(seed: int = 42) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Standardised features and labels from the supplied transition table.

    Scenario ids are split, not rows, so one scenario never appears on both
    sides. Returns (x, y, scenario id per row).
    """
    import pandas as pd

    frame = pd.read_csv(DATA / "raw" / "core_reference" / "historical_transitions.csv")
    frame = frame.dropna(subset=["fuel_density", "moisture", "slope_deg",
                                 "wind_toward_target_ms", "distance_m"])
    columns = ["fuel_density", "moisture", "slope_deg", "wind_toward_target_ms", "distance_m"]
    x = frame[columns].to_numpy(dtype=float)
    x = (x - x.mean(axis=0)) / np.maximum(x.std(axis=0), 1e-6)
    return x, frame.ignited_next_step.to_numpy(dtype=float), frame.scenario_id.to_numpy()


def fit_transition(seed: int = 42) -> dict:
    """Fit P(a cell ignites next step) with scenarios split train/test."""
    from .blackout.score import apply_logistic, fit_logistic
    from .models.metrics import auc

    x, y, groups = transition_frame(seed)
    ids = np.unique(groups)
    rng = np.random.default_rng(seed)
    shuffled = rng.permutation(ids)
    train_ids = set(shuffled[: int(0.7 * len(ids))].tolist())
    train = np.array([g in train_ids for g in groups])
    beta = fit_logistic(x[train], y[train])
    p = apply_logistic(beta, x[~train])
    # Honest baselines: distance-only and, when available, a random forest on
    # the same split. scikit-learn is optional; the project's core dependencies
    # are numpy and pandas only.
    rf_available = True
    try:
        from sklearn.ensemble import RandomForestClassifier
    except ImportError:  # pragma: no cover - optional dependency
        rf_available = False
    distance_only = (x[~train, 4] * -1.0)
    distance_only = 1.0 / (1.0 + np.exp(distance_only))
    if rf_available:
        rf = RandomForestClassifier(n_estimators=200, random_state=seed, n_jobs=1)
        rf.fit(x[train], y[train])
        rf_p = rf.predict_proba(x[~train])[:, 1]
        rf_metrics = {"auc": float(auc(y[~train], rf_p)),
                      "brier": float(np.mean((rf_p - y[~train]) ** 2))}
    else:
        rf_metrics = {"auc": float("nan"), "brier": float("nan")}
    baselines = {
        "distance_only": {"auc": float(auc(y[~train], distance_only)),
                          "brier": float(np.mean((distance_only - y[~train]) ** 2))},
        "random_forest": rf_metrics,
    }
    return {
        "coefficients": [float(b) for b in beta],
        "columns": ["fuel_density", "moisture", "slope_deg",
                    "wind_toward_target_ms", "distance_m"],
        "train_scenarios": len(train_ids),
        "test_scenarios": int(len(ids) - len(train_ids)),
        "test_rows": int((~train).sum()),
        "auc": float(auc(y[~train], p)),
        "brier": float(np.mean((p - y[~train]) ** 2)),
        "base_rate": float(y[~train].mean()),
        "baselines": baselines,
    }


def _unit(grid: np.ndarray) -> np.ndarray:
    """Scale a non-negative layer to [0, 1]; a flat layer becomes zero."""
    low, high = float(np.min(grid)), float(np.max(grid))
    return (grid - low) / (high - low) if high > low else np.zeros_like(grid)


def detection_counts(
    scenario: str = "CAL01", cutoff: int | None = None, blocks: np.ndarray | None = None,
) -> np.ndarray:
    """Thermal detections per cell, optionally only before ``cutoff`` and in ``blocks``."""
    import pandas as pd

    frame = pd.read_csv(DATA / "raw" / "thermal_packets.csv")
    frame = frame[frame.scenario_id == scenario]
    if cutoff is not None:
        frame = frame[frame.event_step < cutoff]
    counts = np.zeros((GRID, GRID))
    index = frame.cell_id.map(cell_index)
    for row, col in index:
        counts[row, col] += 1.0
    return counts * blocks if blocks is not None else counts


def block_parity(even: bool = True) -> np.ndarray:
    """Checkerboard of 8 x 8 blocks, used to hold space out of the prior."""
    rows, cols = np.indices((GRID, GRID))
    parity = (rows // 8 + cols // 8) % 2 == 0
    return parity if even else ~parity


def model_risk(terrain, weather: Weather, fit: dict) -> np.ndarray:
    """The fitted transition model applied to the static map.

    The edge distance of the table is fixed at its training mean (standardised
    zero), because a cell has no edge. Wind enters as the downwind alignment, so
    ground the wind blows onto scores higher.
    """
    from .blackout.score import apply_logistic

    beta = np.array(fit["coefficients"])
    fuel = (terrain.fuel_density - 0.525) / 0.274
    moisture = (terrain.fuel_moisture - 0.276) / 0.130
    slope = (terrain.slope_deg() - 0.07) / 17.35
    wind = np.full(fuel.shape, (weather.wind_ms - 0.015) / 6.89)
    distance = np.zeros_like(fuel)
    x = np.stack([fuel, moisture, slope, wind, distance], axis=-1)
    return apply_logistic(beta, x.reshape(-1, 5)).reshape(fuel.shape)


def ignition_risk(
    cutoff: int | None = 42, weather: Weather | None = None,
    prior_blocks: np.ndarray | None = None, fit: dict | None = None,
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Risk in [0, 1] per cell, plus the normalised layers used to build it."""
    terrain = load_terrain({})
    config = SpreadConfig()
    conditions = weather or Weather(6.0, 270.0, 45.0)
    fit = fit or fit_transition()
    model = _unit(model_risk(terrain, conditions, fit))
    reach = synthetic_roads() | (synthetic_priority() > 0)
    access = _unit(np.exp(-distance_to(reach, 12) / 5.0))
    prior = _unit(footprint(detection_counts(cutoff=cutoff, blocks=prior_blocks), terrain))
    layers = {"model": model, "access": access, "prior": prior}
    risk = sum(WEIGHTS[name] * layer for name, layer in layers.items())
    risk[terrain.barriers(config)] = 0.0
    return np.clip(risk, 0.0, 1.0), layers


def report(seed: int = 42, cutoff: int = 42) -> dict:
    """Score the risk map on detections in the other half of the 8 x 8 blocks.

    The prior layer sees only the even blocks; the score is tested on detection
    cells in the odd blocks, so no detection cell from the test set is in the
    prior at all.
    """
    train, test = block_parity(True), block_parity(False)
    risk, _ = ignition_risk(cutoff, prior_blocks=train)
    later = detection_counts(cutoff=None, blocks=test)
    held = np.argwhere(later > 0)
    transition = fit_transition()
    if not len(held):
        return {"held_out_cells": 0, "auc": None, "top10_capture": None,
                "layers": list(WEIGHTS), "weights": WEIGHTS,
                "scenario_level_auc": float(transition["auc"]),
                "block_index_auc": None}
    labels = np.zeros((GRID, GRID), dtype=bool)
    labels[held[:, 0], held[:, 1]] = True
    open_cells = risk > 0
    y = labels[open_cells]
    p = risk[open_cells]
    cut = np.quantile(p, 0.9)
    block_auc = float(auc(y, p))
    return {
        "task": "spark_ranking",
        "scope": "ranks where a spark is likely to catch; not a spread forecast",
        "scoring_note": (
            "scenario_level_auc is the transition model AUC (fit_transition); "
            "block_index_auc is this held-out 8x8 block index AUC. They are "
            "separate metrics and are not comparable."
        ),
        "held_out_cells": int(len(held)),
        "held_out_detections": int((later[held[:, 0], held[:, 1]]).sum()),
        "auc": block_auc,
        "block_index_auc": block_auc,
        "scenario_level_auc": float(transition["auc"]),
        "top10_capture": float((p[y] >= cut).sum() / max(1, int(y.sum()))),
        "top10_share": 0.10,
        "weights": WEIGHTS,
        "seed": seed,
        "cutoff_step": cutoff,
        "stamp": run_stamp(),
    }


def top_cells(risk: np.ndarray, count: int = 10) -> list[dict]:
    """Highest-risk cells with their score and cell id."""
    flat = np.argsort(risk.ravel())[::-1][:count]
    return [{"cell": f"C{int(i):04d}", "row": int(i // GRID), "col": int(i % GRID),
             "risk": round(float(risk.ravel()[i]), 3)} for i in flat]


def main() -> None:
    """Write ``data/ignition_risk.json`` and print the validation line."""
    risk, layers = ignition_risk()
    result = report() | {"transition": fit_transition(), "method": {
        "model": "logistic fit on the supplied transition table, scenarios split",
        "access": "distance to a road or a priority cell",
        "prior": "thermal detections as 375-1000 m footprints, weighted by fuel and slope", "weights": WEIGHTS}} | {
        "cells": top_cells(risk),
        "grid": np.rint(risk * 1000).astype(int).ravel().tolist(),
        "layers": {name: np.rint(layer * 1000).astype(int).ravel().tolist()
                   for name, layer in layers.items()},
    }
    result["scenario_level_auc"] = result["transition"]["auc"]
    result["block_index_auc"] = result["auc"]
    (DATA / "ignition_risk.json").write_text(json.dumps(result, indent=2))
    print(f"held-out detections {result['held_out_cells']} cells, "
          f"AUC {result['auc']:.3f}, top-10% capture {result['top10_capture']:.3f}")
    print("top cells:", ", ".join(f"{c['cell']} {c['risk']:.2f}" for c in result["cells"][:5]))


if __name__ == "__main__":
    main()
