"""Delayed sensor packets and the CAL01-fitted thermal sensor model."""

import numpy as np
import pandas as pd

from ..io.clean import RAW, cell_index, load_thermal, load_weather_packets
from ..io.calibrate import FIT_STEPS
from ..io.series import series_from_packets
from ..physics.weather import Weather

MIN_LAG_STEPS = 2  # 20 minutes; configurable
HOT = 0.5
BINS = np.linspace(0.0, 1.0, 11)


def apply_lag(packets: pd.DataFrame, min_lag_steps: int) -> pd.DataFrame:
    """A packet arrives at its supplied time, but never sooner than the minimum lag."""
    earliest = packets.event_step + min_lag_steps
    return packets.assign(available_step=np.maximum(packets.available_step, earliest))


class Feed:
    """Packets of one scenario. Every accessor only returns what has arrived by ``now``."""

    def __init__(self, thermal: pd.DataFrame, weather: pd.DataFrame, scenario: str,
                 min_lag_steps: int = MIN_LAG_STEPS) -> None:
        self.scenario = scenario
        t = apply_lag(thermal, min_lag_steps)
        cells = np.array([cell_index(c) for c in t.cell_id]).reshape(-1, 2)
        self.thermal = t.assign(row=cells[:, 0], col=cells[:, 1])
        self.weather = apply_lag(weather.assign(scenario_id=scenario), min_lag_steps)

    def arrived(self, now: int) -> pd.DataFrame:
        """Thermal packets that arrive exactly at ``now``."""
        return self.thermal[self.thermal.available_step == now]

    def seen(self, now: int) -> pd.DataFrame:
        """All thermal packets received up to ``now``."""
        return self.thermal[self.thermal.available_step <= now]

    def weather_at(self, now: int) -> Weather:
        """Latest weather that can be known at ``now``."""
        return series_from_packets(self.weather, self.scenario, now, as_of=now).at(now)


def supplied_feed(scenario: str, min_lag_steps: int = MIN_LAG_STEPS) -> Feed:
    """Feed built from the supplied CSVs."""
    thermal, weather = load_thermal({}), load_weather_packets({})
    return Feed(thermal[thermal.scenario_id == scenario],
                weather[weather.scenario_id == scenario], scenario, min_lag_steps)


def truth_tables() -> dict[int, dict[str, np.ndarray]]:
    """CAL01 truth per checkpoint as 64 x 64 boolean grids."""
    out: dict[int, dict[str, np.ndarray]] = {}
    for step, rows in pd.read_csv(RAW / "calibration_truth.csv").groupby("cutoff_step"):
        rows = rows.sort_values("cell_id")
        names = ("burning_now", "affected_now", "new_affected_3", "new_affected_6", "burnable")
        out[int(step)] = {n: rows[n].to_numpy().reshape(64, 64).astype(bool) for n in names}
    return out


def sensor_model(fit_steps: tuple[int, ...] = FIT_STEPS) -> tuple[np.ndarray, np.ndarray]:
    """Value distribution per class (unburned, burning, burned) on CAL01 fit steps.

    Returns (probability per bin, raw values grouped as an object array).
    """
    feed, truth = supplied_feed("CAL01"), truth_tables()
    values: list[list[np.ndarray]] = [[], [], []]
    for step in fit_steps:
        rows = feed.thermal[feed.thermal.event_step == step]
        cells = (rows.row.to_numpy(), rows.col.to_numpy())
        burning = truth[step]["burning_now"][cells]
        kind = np.where(burning, 1, np.where(truth[step]["affected_now"][cells], 2, 0))
        for k in range(3):
            values[k].append(rows.value.to_numpy()[kind == k])
    raw = [np.concatenate(v) for v in values]
    table = np.array([np.histogram(v, BINS)[0] + 1.0 for v in raw])
    return table / table.sum(1, keepdims=True), np.array(raw, dtype=object)
