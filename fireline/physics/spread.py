"""Spread probability factors (Rothermel-inspired, not the Rothermel equations)."""

import math

import numpy as np

from .config import CELL_M, SpreadConfig
from .terrain import FloatGrid, Terrain
from .weather import Weather

# (d_row, d_col) offsets of the 8 neighbours.
NEIGHBOURS: tuple[tuple[int, int], ...] = (
    (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1),
)


def downwind_unit(wind_from_deg: float) -> tuple[float, float]:
    """Unit vector (north, east) pointing where the wind blows to."""
    rad = math.radians(wind_from_deg)
    return -math.cos(rad), -math.sin(rad)


def wind_factor(weather: Weather, d_row: int, d_col: int, config: SpreadConfig) -> float:
    """Exponential wind alignment using the cosine between spread and wind."""
    north, east = downwind_unit(weather.wind_from_deg)
    cos_angle = (d_row * north + d_col * east) / math.hypot(d_row, d_col)
    return math.exp(weather.wind_ms * (config.wind_c1 + config.wind_c2 * (cos_angle - 1.0)))


def slope_factor(rise_m: FloatGrid, distance_m: float, config: SpreadConfig) -> FloatGrid:
    """Non-linear (exponential in slope angle) uphill boost and downhill damping."""
    angle = np.degrees(np.arctan(rise_m / distance_m))
    return np.exp(config.slope_coeff * np.clip(angle, *config.slope_clip_deg))


def moisture_damping(moisture: FloatGrid, extinction: float) -> FloatGrid:
    """Rothermel's moisture damping polynomial, zero at the extinction moisture."""
    r = np.clip(moisture / extinction, 0.0, 1.0)
    return np.clip(1.0 - 2.59 * r + 5.11 * r**2 - 3.52 * r**3, 0.0, 1.0)


def dead_moisture(terrain: Terrain, weather: Weather, config: SpreadConfig) -> FloatGrid:
    """Dead fuel moisture responds to humidity; live fuel does not."""
    shift = (weather.humidity_pct - config.reference_rh) * config.humidity_to_moisture
    return np.clip(terrain.fuel_moisture + shift, 0.02, 1.0)


def fuel_factor(terrain: Terrain, weather: Weather, config: SpreadConfig) -> FloatGrid:
    """Fuel load times the live/dead weighted moisture response."""
    live_share = np.zeros_like(terrain.fuel_density)
    live_wet = np.ones_like(terrain.fuel_density)
    for cover, share in config.live_fraction.items():
        mask = terrain.land_cover == cover
        live_share[mask] = share
        live_wet[mask] = config.live_moisture[cover]
    dead = moisture_damping(dead_moisture(terrain, weather, config), config.moisture_extinction)
    live = np.clip(1.0 - live_wet / config.live_extinction, 0.0, 1.0)
    load = np.where(terrain.fuel_density > 0, 0.4 + terrain.fuel_density, 0.0)
    return load * ((1.0 - live_share) * dead + live_share * live)


def shift_grid(grid: np.ndarray, d_row: int, d_col: int, fill: float | bool = 0) -> np.ndarray:
    """Move values by (d_row, d_col) without wrapping around the edges."""
    out = np.full_like(grid, fill)
    rows, cols = grid.shape
    out[max(d_row, 0):rows + min(d_row, 0), max(d_col, 0):cols + min(d_col, 0)] = grid[
        max(-d_row, 0):rows + min(-d_row, 0), max(-d_col, 0):cols + min(-d_col, 0)
    ]
    return out


def edge_probability(
    terrain: Terrain,
    weather: Weather,
    fuel: FloatGrid,
    d_row: int,
    d_col: int,
    config: SpreadConfig,
) -> FloatGrid:
    """Per target cell, the chance of ignition from its neighbour at (-d_row, -d_col)."""
    distance = CELL_M * math.hypot(d_row, d_col)
    source_elevation = shift_grid(terrain.elevation.astype(float), d_row, d_col, fill=np.nan)
    rise = np.nan_to_num(terrain.elevation - source_elevation)
    rate = (
        config.base_rate
        * fuel
        * wind_factor(weather, d_row, d_col, config)
        * slope_factor(rise, distance, config)
        * (CELL_M / distance)
    )
    return 1.0 - np.exp(-rate)
