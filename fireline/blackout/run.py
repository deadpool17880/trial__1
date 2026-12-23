"""``make blackout``: fit on CAL01 steps 18-42, predict every sector, score."""

import argparse
import json
import time
from pathlib import Path

import numpy as np

from ..io.calibrate import FIT_STEPS, HELD_STEPS
from ..io.clean import cell_index, load_terrain
from ..io.layers import synthetic_wui
from ..meta import run_stamp
from ..models.metrics import interval
from ..physics.config import BLACKOUT_STEPS, SpreadConfig
from .dispatch import confidence, targets
from .filter import MEMBERS, TEMPER
from .packets import MIN_LAG_STEPS, Feed, sensor_model, supplied_feed, truth_tables
from .predict import HORIZONS, base_rates, calibrate, probabilities, raw_features
from .score import scores
from .simworld import SECTORS, simulate_sector

DATA = Path(__file__).resolve().parents[2] / "data"
CHECKPOINTS = FIT_STEPS + HELD_STEPS
ALL: tuple[float | None, ...] = (TEMPER, 0.0, None)
EVERY_STEP = tuple(range(BLACKOUT_STEPS + 1))


def evaluate(
    predictions: dict[str, np.ndarray], truth: dict[int, dict[str, np.ndarray]],
    steps: tuple[int, ...],
) -> dict[str, dict[str, dict[str, float]]]:
    """Scores per horizon and model, pooled over ``steps``, with a Brier interval."""
    wui = synthetic_wui()
    out: dict = {}
    for h, horizon in enumerate(HORIZONS):
        y = np.concatenate([truth[t][f"new_affected_{horizon}"][truth[t]["burnable"]]
                            for t in steps])
        homes = np.concatenate([wui[truth[t]["burnable"]] for t in steps])
        table = {}
        for name, p in predictions.items():
            prob = np.concatenate([p[t, h][truth[t]["burnable"]] for t in steps])
            table[name] = scores(y, prob, homes) | {
                "brier_ci95": interval((prob - y) ** 2, seed=0),
            }
        out[f"{horizon * 10}min"] = table
    return out


class Blackout:
    """The fitted models, able to predict any sector."""

    def __init__(self, seed: int, lag: int = MIN_LAG_STEPS) -> None:
        self.seed, self.lag = seed, lag
        self.terrain, self.ignition = load_terrain({}), cell_index("C2015")
        self.likelihood, self.raw_values = sensor_model()
        self.burnable = ~self.terrain.barriers(SpreadConfig())
        self.truth = truth_tables()
        cal = self._features(supplied_feed("CAL01", lag), CHECKPOINTS)
        self.betas = calibrate(cal, self.truth, FIT_STEPS)
        self.rates = base_rates(self.truth, FIT_STEPS)
        self.cal01 = probabilities(cal, self.betas, self.burnable, self.rates)

    def _features(
        self, feed: Feed, steps: tuple[int, ...], tempers: tuple[float | None, ...] = ALL,
    ) -> dict[float | None, np.ndarray]:
        return {
            t: raw_features(self.terrain, self.ignition, feed, self.likelihood,
                            self.seed, steps, t)
            for t in tempers
        }

    def predict(
        self, feed: Feed, steps: tuple[int, ...], tempers: tuple[float | None, ...] = ALL,
    ) -> dict[str, np.ndarray]:
        """Probabilities of every model whose ensemble is in ``tempers``."""
        features = self._features(feed, steps, tempers)
        return probabilities(features, self.betas, self.burnable, self.rates)


def write_blind(model: Blackout) -> None:
    """Save every-step grids and a checkpoint CSV for the unscored supplied sectors."""
    folder = DATA / "blackout"
    folder.mkdir(exist_ok=True)
    rows = ["scenario_id,cutoff_step,cell_id,p_new_30min,p_new_60min"]
    for name in ("BLIND01", "BLIND02"):
        p = model.predict(supplied_feed(name, model.lag), EVERY_STEP, (TEMPER,))["ours"]
        np.savez_compressed(folder / f"{name}.npz", p30=p[:, 0], p60=p[:, 1])
        for t in CHECKPOINTS:
            rows += [f"{name},{t},C{i:04d},{a:.4f},{b:.4f}"
                     for i, (a, b) in enumerate(zip(p[t, 0].ravel(), p[t, 1].ravel()))]
    (DATA / "blind_predictions.csv").write_text("\n".join(rows) + "\n")


def pooled_sim(model: Blackout) -> dict:
    """Score the synthetic sectors, pooled, plus per-sector Brier at 60 minutes."""
    pooled: dict[str, list[np.ndarray]] = {}
    truth: dict[int, dict[str, np.ndarray]] = {}
    per_sector = []
    for k, (template, rate) in enumerate(SECTORS):
        feed, sector_truth = simulate_sector(
            model.terrain, model.ignition, template, rate, model.seed + 1000 + k,
            model.raw_values, model.lag)
        p = model.predict(feed, CHECKPOINTS)
        brier = {n: v["brier"] for n, v in
                 evaluate(p, sector_truth, CHECKPOINTS)["60min"].items()}
        per_sector.append({"weather": template, "base_rate": rate, "brier_60min": brier})
        # Re-key by (sector, step) so that all sectors pool into one score.
        for i, t in enumerate(CHECKPOINTS):
            truth[k * 100 + i] = sector_truth[t]
        for name, value in p.items():
            pooled.setdefault(name, []).append(value[list(CHECKPOINTS)])
    keys = tuple(sorted(truth))
    index = {key: n for n, key in enumerate(keys)}
    stacked = {name: np.concatenate(v) for name, v in pooled.items()}
    ordered = {index[key]: truth[key] for key in keys}
    return {"scores": evaluate(stacked, ordered, tuple(ordered)), "per_sector": per_sector}


def main() -> None:
    """Run everything and write ``data/blackout_report.json``."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--lag-min", type=int, choices=(20, 30, 40), default=20)
    args = parser.parse_args()
    start = time.time()
    model = Blackout(args.seed, args.lag_min // 10)
    write_blind(model)
    share = 0.05
    dispatch = {}
    for t in HELD_STEPS:
        p60 = model.cal01["ours"][t, 1]
        chosen = targets(p60, model.burnable, share)
        dispatch[str(t)] = {
            "targets": int(chosen.sum()),
            "confidence": confidence(p60, chosen),
        }
    report = {
        "seed": args.seed, "min_lag_min": args.lag_min, "members": MEMBERS, "temper": TEMPER,
        "fit_steps": FIT_STEPS, "held_out_steps": HELD_STEPS,
        "cal01_held_out": evaluate(model.cal01, model.truth, HELD_STEPS),
        "simulated_sectors": pooled_sim(model),
        "blind01_blind02": "no truth supplied: predictions written, not scored",
        "dispatch": {"target_share": share, "cal01_held_out": dispatch,
                     "note": "top-risk cells an incident commander would defend first"},
        "stamp": run_stamp(),
    }
    suffix = "" if args.lag_min == 20 else f"_lag{args.lag_min}"
    (DATA / f"blackout_report{suffix}.json").write_text(json.dumps(report, indent=2))
    for title, block in (("CAL01 held out (supplied)", report["cal01_held_out"]),
                         ("SIMULATED sectors (synthetic)",
                          report["simulated_sectors"]["scores"])):
        for horizon, table in block.items():
            print(f"\n{title}, {horizon}")
            for name, s in table.items():
                print(f"  {name:19s} brier {s['brier']:.4f} logloss {s['log_loss']:.4f} "
                      f"prauc {s['pr_auc']:.3f} wuiFAR {s['wui_false_alarm_rate']:.3f} "
                      f"pos {s['positives']}/{s['n']}")
    for row in report["simulated_sectors"]["per_sector"]:
        print(row["weather"], row["base_rate"],
              {k: round(v, 4) for k, v in row["brier_60min"].items()})
    print(f"\nseconds {time.time() - start:.1f}")


if __name__ == "__main__":
    main()
