"""Score the model on CAL01 truth, given the true state at each checkpoint."""

import json

import numpy as np
import pandas as pd

from ..io.clean import RAW, cell_index, load_terrain, load_weather_packets
from ..io.series import series_from_packets
from ..physics.config import SpreadConfig
from .features import features
from .metrics import report
from .net import load, predict


def evaluate_cal01() -> dict:
    """AUC and Brier for new spread on cells within reach, against distance-only rank."""
    terrain, params, config = load_terrain({}), load(), SpreadConfig()
    packets = load_weather_packets({})
    truth = pd.read_csv(RAW / "calibration_truth.csv")
    collected: dict[str, list[np.ndarray]] = {k: [] for k in ("y3", "y6", "p30", "p60", "d")}
    for step, rows in truth.groupby("cutoff_step"):
        state = np.zeros((64, 64), dtype=int)
        labels = {3: np.zeros((64, 64), bool), 6: np.zeros((64, 64), bool)}
        for row in rows.itertuples():
            cell = cell_index(row.cell_id)
            state[cell] = 1 if row.burning_now else 2 if row.affected_now else 0
            labels[3][cell], labels[6][cell] = row.new_affected_3, row.new_affected_6
        weather = series_from_packets(packets, "CAL01", int(step), as_of=int(step)).at(int(step))
        x = features(terrain, state == 1, weather, config)
        near = (state == 0) & ~terrain.barriers(config) & (x[..., 0] < 1.0)
        p30, p60 = predict(params, x[near])
        for key, value in zip(collected, (labels[3][near], labels[6][near], p30, p60, -x[near][:, 0])):
            collected[key].append(value)
    c = {k: np.concatenate(v) for k, v in collected.items()}
    order = np.argsort(np.argsort(c["d"])) / len(c["d"])
    return {
        "30min": report(c["y3"], c["p30"]), "60min": report(c["y6"], c["p60"]),
        "distance_only_auc": [report(c["y3"], order)["auc"], report(c["y6"], order)["auc"]],
    }


if __name__ == "__main__":
    result = evaluate_cal01()
    print(json.dumps({k: v if k.startswith("dist") else
                      {m: round(v[m], 4) for m in ("auc", "brier", "reliability", "base_rate", "n")}
                      for k, v in result.items()}))
