"""Static landscape arrays. Row index increases northward, column eastward (assumed)."""

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from .config import CELL_M, GRID, SpreadConfig

FloatGrid = npt.NDArray[np.float64]
BoolGrid = npt.NDArray[np.bool_]


@dataclass(frozen=True)
class Terrain:
    """Cleaned 64 x 64 layers: metres, 0-1 fuel density and moisture, cover names."""

    elevation: FloatGrid
    fuel_density: FloatGrid
    fuel_moisture: FloatGrid
    land_cover: npt.NDArray[np.str_]
    water: BoolGrid

    def __post_init__(self) -> None:
        for name in ("elevation", "fuel_density", "fuel_moisture", "land_cover", "water"):
            if getattr(self, name).shape != (GRID, GRID):
                raise ValueError(f"{name} must be {GRID}x{GRID}")
        if not np.isfinite(self.elevation).all():
            raise ValueError("elevation must be finite")
        for name in ("fuel_density", "fuel_moisture"):
            values = getattr(self, name)
            if not ((values >= 0) & (values <= 1)).all():
                raise ValueError(f"{name} must lie in [0, 1]")

    def slope_deg(self) -> FloatGrid:
        """Gradient magnitude per cell, in degrees."""
        d_row, d_col = np.gradient(self.elevation, CELL_M)
        return np.degrees(np.arctan(np.hypot(d_row, d_col)))

    def barriers(self, config: SpreadConfig) -> BoolGrid:
        """Cells that can never burn: water, rock, no fuel or extreme slope."""
        return (
            self.water
            | (self.land_cover == "rock")
            | (self.fuel_density <= 0)
            | (self.slope_deg() >= config.extreme_slope_deg)
        )
