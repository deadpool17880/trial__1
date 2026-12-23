"""``make band``: range of the BLIND01/02 probabilities over three filter seeds."""

import argparse

import numpy as np

from .filter import TEMPER
from .packets import supplied_feed
from .run import DATA, EVERY_STEP, Blackout


def main() -> None:
    """Save the minimum and maximum per cell, step and horizon."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    model = Blackout(args.seed)
    for sector in ("BLIND01", "BLIND02"):
        runs = []
        for seed in range(args.seed, args.seed + 3):
            model.seed = seed  # the calibration stays fixed; only the filter's luck changes
            feed = supplied_feed(sector, model.lag)
            runs.append(model.predict(feed, EVERY_STEP, (TEMPER,))["ours"])
        low, high = np.min(runs, 0), np.max(runs, 0)
        np.savez_compressed(DATA / "blackout" / f"{sector}_band.npz",
                            low30=low[:, 0], low60=low[:, 1],
                            high30=high[:, 0], high60=high[:, 1])
        print(sector, "mean 60 min range", float((high - low)[:, 1].mean()))


if __name__ == "__main__":
    main()
