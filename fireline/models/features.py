"""Per-cell features from what is known now. No future weather or state."""

import numpy as np

from ..physics.config import SpreadConfig
from ..physics.spread import dead_moisture, downwind_unit, fuel_factor, shift_grid
from ..physics.terrain import Terrain
from ..physics.weather import Weather


def box_mean(grid: np.ndarray, radius: int) -> np.ndarray:
    """Mean over a (2r+1) square window."""
    size = 2 * radius + 1
    padded = np.pad(grid.astype(float), radius, mode="edge")
    total = np.pad(padded.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    window = total[size:, size:] - total[:-size, size:] - total[size:, :-size] + total[:-size, :-size]
    return window / size**2


def distance_to(mask: np.ndarray, limit: int = 13) -> np.ndarray:
    """Chebyshev distance in cells to ``mask``, capped at ``limit``."""
    distance = np.full(mask.shape, limit, dtype=float)
    reached = mask.copy()
    for step in range(limit):
        distance[reached & (distance == limit)] = step
        grown = reached.copy()
        for d_row in (-1, 0, 1):
            for d_col in (-1, 0, 1):
                grown |= shift_grid(reached, d_row, d_col, False)
        reached = grown
    return distance


def upwind_fire(burning: np.ndarray, weather: Weather, angle: float) -> np.ndarray:
    """Distance-weighted fire found looking upwind, rotated by ``angle`` degrees."""
    north, east = downwind_unit(weather.wind_from_deg + angle)
    found = np.zeros(burning.shape)
    for k in range(1, 11):
        moved = shift_grid(burning, round(k * north), round(k * east), False)
        found = np.maximum(found, moved / np.sqrt(k))
    return found


def features(
    terrain: Terrain, burning: np.ndarray, weather: Weather, config: SpreadConfig
) -> np.ndarray:
    """Array of shape (64, 64, F). Column 0 is distance to fire."""
    fuel = fuel_factor(terrain, weather, config)
    wind = weather.wind_ms / 10.0
    ahead = upwind_fire(burning, weather, 0.0)
    elevation = terrain.elevation
    layers = [
        distance_to(burning) / 13.0,
        box_mean(burning, 1),
        box_mean(burning, 3),
        box_mean(burning, 6),
        ahead,
        upwind_fire(burning, weather, 35.0),
        upwind_fire(burning, weather, -35.0),
        ahead * wind,
        fuel,
        box_mean(fuel, 3),
        dead_moisture(terrain, weather, config) * 3.0,
        (elevation - box_mean(elevation, 3)) / 30.0,
        np.full(fuel.shape, wind),
        np.full(fuel.shape, weather.humidity_pct / 100.0),
    ]
    return np.stack(layers, axis=-1)
