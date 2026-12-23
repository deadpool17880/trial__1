"""Fit spread rate and burn duration to CAL01 (steps 18-42; 54 and 66 held out)."""

from dataclasses import replace

import numpy as np
import pandas as pd

from ..physics.config import SpreadConfig
from ..physics.engine import Simulation
from .clean import RAW, cell_index, load_terrain, load_weather_packets
from .series import series_from_packets

FIT_STEPS, HELD_STEPS = (18, 30, 42), (54, 66)


def evaluate(config: SpreadConfig, seeds: int = 5) -> dict[int, dict[str, float]]:
    """Mean affected area and overlap (IoU) with CAL01 truth at each checkpoint."""
    terrain = load_terrain({})
    weather = series_from_packets(load_weather_packets({}), "CAL01", 72)
    truth = pd.read_csv(RAW / "calibration_truth.csv")
    masks = {}
    for step, rows in truth.groupby("cutoff_step"):
        mask = np.zeros((64, 64), dtype=bool)
        for cell in rows.cell_id[rows.affected_now == 1]:
            mask[cell_index(cell)] = True
        masks[int(step)] = mask
    out = {s: {"truth_ha": float(m.sum()), "sim_ha": 0.0, "iou": 0.0} for s, m in masks.items()}
    for seed in range(seeds):
        sim = Simulation(terrain, [cell_index("C2015")], seed, weather, config)
        for step in range(1, max(masks) + 1):
            sim.step()
            if step in masks:
                hit = sim.state > 0
                out[step]["sim_ha"] += hit.sum() / seeds
                out[step]["iou"] += (hit & masks[step]).sum() / (hit | masks[step]).sum() / seeds
    return out


def fit() -> tuple[float, int]:
    """Grid search minimising mean log area error minus overlap on the fit steps."""

    def loss(params: tuple[float, int]) -> float:
        rate, burn = params
        result = evaluate(replace(SpreadConfig(), base_rate=rate, burn_steps=burn,
                                  heavy_burn_steps=burn + 2), seeds=3)
        return float(np.mean([
            abs(np.log((result[s]["sim_ha"] + 1) / result[s]["truth_ha"])) - result[s]["iou"]
            for s in FIT_STEPS
        ]))

    grid = [(r, b) for r in (0.35, 0.45, 0.6, 0.8, 1.0) for b in (5, 7, 9, 12)]
    return min(grid, key=loss)
