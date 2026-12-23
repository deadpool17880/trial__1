"""Stochastic downwind ember jumps."""

import math
from dataclasses import dataclass

import numpy as np

from .config import GRID, SpreadConfig
from .spread import downwind_unit
from .terrain import BoolGrid, FloatGrid
from .weather import Weather


@dataclass(frozen=True)
class SpotFire:
    """One ember ignition: the step it was lit and the source and target cells."""

    step: int
    source: tuple[int, int]
    target: tuple[int, int]


def spot_probability(weather: Weather, dead_moist: FloatGrid, config: SpreadConfig) -> FloatGrid:
    """Chance a burning cell throws a viable ember: rises with wind, falls with moisture."""
    excess = max(0.0, weather.wind_ms - config.spot_min_wind_ms)
    dryness = np.clip(1.0 - dead_moist / config.moisture_extinction, 0.0, 1.0)
    return np.clip(config.spot_rate * excess * dryness, 0.0, 1.0)


def throw_embers(
    step: int,
    burning: BoolGrid,
    receptive: BoolGrid,
    probability: FloatGrid,
    weather: Weather,
    draws: np.ndarray,
    config: SpreadConfig,
) -> list[SpotFire]:
    """Jump 1..spot_max_cells downwind. ``draws`` has shape (3, GRID, GRID) in [0, 1)."""
    north, east = downwind_unit(weather.wind_from_deg)
    heading = math.atan2(east, north)
    spots: list[SpotFire] = []
    taken: set[tuple[int, int]] = set()
    for row, col in np.argwhere(burning & (draws[0] < probability)):
        reach = 1 + int(draws[1, row, col] * config.spot_max_cells)
        angle = heading + math.radians((2 * draws[2, row, col] - 1) * config.spot_jitter_deg)
        target = (
            int(row + round(reach * math.cos(angle))),
            int(col + round(reach * math.sin(angle))),
        )
        inside = 0 <= target[0] < GRID and 0 <= target[1] < GRID
        if inside and receptive[target] and target not in taken:
            taken.add(target)
            spots.append(SpotFire(step, (int(row), int(col)), target))
    return spots
