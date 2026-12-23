"""Single source of truth for grid, time and spread constants."""

from dataclasses import dataclass, field

GRID = 64
CELL_M = 100.0
STEP_MIN = 10
BENCH_STEPS = 36
BLACKOUT_STEPS = 72


@dataclass(frozen=True)
class SpreadConfig:
    """Spread constants. base_rate and burn steps are fitted to CAL01; the rest are assumptions."""

    base_rate: float = 0.8
    wind_c1: float = 0.045
    wind_c2: float = 0.131
    slope_coeff: float = 0.078
    slope_clip_deg: tuple[float, float] = (-30.0, 40.0)
    extreme_slope_deg: float = 45.0
    moisture_extinction: float = 0.45
    humidity_to_moisture: float = 0.002
    reference_rh: float = 45.0
    live_fraction: dict[str, float] = field(
        default_factory=lambda: {"forest": 0.6, "shrub": 0.5, "grass": 0.2, "rock": 0.0}
    )
    live_moisture: dict[str, float] = field(
        default_factory=lambda: {"forest": 1.0, "shrub": 0.9, "grass": 0.6, "rock": 1.0}
    )
    live_extinction: float = 1.5
    burn_steps: int = 5
    heavy_burn_steps: int = 7
    heavy_fuel_density: float = 0.6
    spot_rate: float = 0.006
    spot_min_wind_ms: float = 5.0
    spot_max_cells: int = 3
    spot_jitter_deg: float = 20.0
