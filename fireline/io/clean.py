"""Clean the supplied CSVs. Every correction is counted in ``report``."""

from pathlib import Path

import numpy as np
import pandas as pd

from ..physics.config import GRID
from ..physics.terrain import Terrain

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"


def _read(name: str, report: dict[str, int]) -> pd.DataFrame:
    frame = pd.read_csv(RAW / name)
    clean = frame.drop_duplicates().copy()
    report["duplicates_removed"] = len(frame) - len(clean)
    return clean


def cell_index(cell_id: str) -> tuple[int, int]:
    """``C2015`` -> (row 31, col 31); ids are row * 64 + col."""
    return divmod(int(cell_id[1:]), GRID)


def load_terrain(report: dict[str, int]) -> Terrain:
    """Terrain in metres; bad fuel values become the land-cover median."""
    t = _read("core_reference/terrain.csv", report)
    if t.cell_id.duplicated().any() or len(t) != GRID * GRID:
        raise ValueError("terrain needs exactly one row per cell")
    t = t.sort_values("cell_id")
    feet = t.elevation_unit == "ft"
    report["feet_converted"] = int(feet.sum())
    t.loc[feet, "elevation"] *= 0.3048
    for col in ("fuel_density", "fuel_moisture"):
        bad = ~t[col].between(0, 1)
        report[f"{col}_imputed"] = int(bad.sum())
        t.loc[bad, col] = np.nan
        t[col] = t[col].fillna(t.groupby("land_cover")[col].transform("median"))

    def grid(col: str) -> np.ndarray:
        return t[col].to_numpy().reshape(GRID, GRID)

    return Terrain(
        grid("elevation").astype(float),
        grid("fuel_density").astype(float),
        grid("fuel_moisture").astype(float),
        grid("land_cover").astype(str),
        np.zeros((GRID, GRID), dtype=bool),
    )


def load_thermal(report: dict[str, int]) -> pd.DataFrame:
    """Thermal packets as fractions; blank and out-of-range readings are dropped."""
    p = _read("thermal_packets.csv", report)
    value = p.thermal_value.where(p.thermal_unit != "pct", p.thermal_value / 100)
    good = value.between(0, 1)
    report["invalid_readings_dropped"] = int((~good).sum())
    return p.assign(value=value)[good]


def load_weather_packets(report: dict[str, int]) -> pd.DataFrame:
    """Weather packets in m/s; impossible values become missing."""
    w = _read("weather_packets.csv", report)
    w["wind_ms"] = w.wind_speed.where(w.speed_unit != "km/h", w.wind_speed / 3.6)
    limits = {"wind_ms": (0, 40), "wind_from_deg": (0, 360), "humidity_pct": (0, 100)}
    for col, (low, high) in limits.items():
        bad = w[col].notna() & ~w[col].between(low, high)
        report[f"{col}_invalid"] = int(bad.sum())
        w.loc[bad, col] = np.nan
    return w
