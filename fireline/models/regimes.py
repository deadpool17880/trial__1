"""Training and held-out data from randomised simulator runs."""

from dataclasses import replace

import numpy as np

from ..physics.config import SpreadConfig
from ..physics.engine import Simulation
from ..physics.terrain import Terrain
from ..physics.weather import ShiftSchedule, Weather
from .features import features

REGIMES = ("train", "strong_wind", "very_dry", "steep")


def draw_run(rng: np.random.Generator, base: Terrain, regime: str, seed: int) -> Simulation:
    """Random weather, moisture, fuel, relief and hidden spread rate."""
    wind = rng.uniform(10, 14) if regime == "strong_wind" else rng.uniform(2, 10)
    moist = rng.uniform(0.5, 0.75) if regime == "very_dry" else rng.uniform(0.8, 1.6)
    relief = rng.uniform(1.6, 2.2) if regime == "steep" else rng.uniform(0.5, 1.5)
    mean = base.elevation.mean()
    terrain = replace(
        base,
        elevation=mean + (base.elevation - mean) * relief,
        fuel_density=np.clip(base.fuel_density * rng.uniform(0.7, 1.3), 0, 1),
        fuel_moisture=np.clip(base.fuel_moisture * moist, 0, 1),
    )
    config = SpreadConfig(base_rate=rng.uniform(0.6, 1.0))
    weather = ShiftSchedule(
        Weather(wind, rng.uniform(0, 360), rng.uniform(25, 65)),
        shift_step=int(rng.integers(8, 28)) if rng.random() < 0.5 else None,
        veer_deg=rng.uniform(-135, 135),
        wind_gain_ms=rng.uniform(0, 2),
    )
    burnable = np.argwhere(~terrain.barriers(config))
    ignition = tuple(int(v) for v in burnable[rng.integers(len(burnable))])
    return Simulation(terrain, [ignition], seed, weather, config)


def dataset(base: Terrain, regime: str, runs: int, seed: int) -> tuple[np.ndarray, ...]:
    """(features, y30, y60) on open cells within reach of the fire (distance < 13)."""
    rng = np.random.default_rng([seed, REGIMES.index(regime)])
    xs, y30s, y60s = [], [], []
    for run in range(runs):
        sim = draw_run(rng, base, regime, seed * 100_000 + run)
        start = int(rng.integers(3, 30))
        for _ in range(start):
            sim.step()
        if not (sim.state == 1).any():
            continue
        # The model is given the nominal config, never the hidden spread rate.
        x = features(sim.terrain, sim.state == 1, sim.schedule.at(start), SpreadConfig())
        cells = np.argwhere((sim.state == 0) & ~sim.barrier & (x[..., 0] < 1.0))
        picked = cells[rng.permutation(len(cells))[:250]]
        index = (picked[:, 0], picked[:, 1])
        for _ in range(3):
            sim.step()
        y30 = sim.state[index] > 0
        for _ in range(3):
            sim.step()
        xs.append(x[index].astype(np.float32))
        y30s.append(y30)
        y60s.append(sim.state[index] > 0)
    return np.concatenate(xs), np.concatenate(y30s), np.concatenate(y60s)
