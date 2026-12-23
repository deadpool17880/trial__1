"""``make train``: fit on ordinary regimes, score on held-out ones."""

import argparse
import json
from pathlib import Path

import numpy as np

from ..io.clean import load_terrain
from ..meta import run_stamp
from .metrics import report
from .net import WEIGHTS, predict, train
from .regimes import REGIMES, dataset


def main() -> None:
    """Train, save weights and write ``data/model_report.json``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    seed = parser.parse_args().seed
    terrain = load_terrain({})
    x, y30, y60 = dataset(terrain, "train", 1500, seed)
    params = train(x, y30, y60, seed)
    np.savez(WEIGHTS, **{f"p{i}": p for i, p in enumerate(params)})
    # Reference: a model that only knows distance to the fire.
    simple = train(x[:, :1], y30, y60, seed, epochs=6)
    results: dict = {"seed": seed, "train_rows": len(x), "regimes": {}, "stamp": run_stamp()}
    for regime in REGIMES:
        # A different seed, so the "train" row is unseen runs from the training regime.
        tx, t30, t60 = dataset(terrain, regime, 300, seed + 1)
        p30, p60 = predict(params, tx)
        d30, d60 = predict(simple, tx[:, :1])
        results["regimes"][regime] = {
            "30min": report(t30, p30), "60min": report(t60, p60),
            "distance_only_30min": report(t30, d30), "distance_only_60min": report(t60, d60),
        }
    Path("data/model_report.json").write_text(json.dumps(results, indent=2))
    for name, r in results["regimes"].items():
        for key, v in r.items():
            print(f"{name:12s} {key:20s} auc {v['auc']:.3f} brier {v['brier']:.4f} "
                  f"rel {v['reliability']:.4f} base {v['base_rate']:.3f} n {v['n']}")


if __name__ == "__main__":
    main()
