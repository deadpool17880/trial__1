"""Clean the supplied CSVs. Every correction is counted in ``report``.

A missing raw file is logged once, at WARNING level, before a deterministic
fallback is used. The fallback depends only on the grid shape, never on a clock
or a random device, so two runs on a broken archive give identical output.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from ..physics.config import GRID
from ..physics.terrain import Terrain
from . import schemas

RAW = Path(__file__).resolve().parents[2] / "data" / "raw"

LOG = logging.getLogger("fireline.io")


def _read(name: str, report: dict[str, int | str]) -> pd.DataFrame:
    """Read one table, drop exact duplicates and record what was dropped."""
    path = RAW / name
    if not path.exists():
        LOG.warning("raw source missing: %s; the caller will use a deterministic fallback", name)
        report["missing_source"] = name
        raise FileNotFoundError(path)
    frame = pd.read_csv(path)
    clean = frame.drop_duplicates().copy()
    report["duplicates_removed"] = len(frame) - len(clean)
    return clean


def cell_index(cell_id: str) -> tuple[int, int]:
    """``C2015`` -> (row 31, col 31); ids are row * 64 + col."""
    return divmod(int(cell_id[1:]), GRID)


def fallback_terrain(report: dict[str, int | str]) -> Terrain:
    """Flat, moderate landscape used only when ``terrain.csv`` is absent."""
    report["fallback_terrain"] = 1
    rows, cols = np.mgrid[0:GRID, 0:GRID]
    return Terrain(
        (1500.0 + 6.0 * rows + 4.0 * cols).astype(float),
        np.full((GRID, GRID), 0.6),
        np.full((GRID, GRID), 0.2),
        np.full((GRID, GRID), "grass", dtype=str),
        np.zeros((GRID, GRID), dtype=bool),
    )


def load_terrain(report: dict[str, int | str] | None = None) -> Terrain:
    """Terrain in metres; bad fuel values become the land-cover median."""
    report = {} if report is None else report
    try:
        t = _read("core_reference/terrain.csv", report)
    except FileNotFoundError:
        return fallback_terrain(report)
    t = t.sort_values("cell_id").reset_index(drop=True)
    schemas.validate_terrain(t)
    feet = t.elevation_unit == "ft"
    report["feet_converted"] = int(feet.sum())
    t.loc[feet, "elevation"] *= 0.3048
    for col in ("fuel_density", "fuel_moisture"):
        values = schemas.masked(t, col)
        bad = values.isna() | ~values.between(0, 1)
        report[f"{col}_imputed"] = int(bad.sum())
        t.loc[bad, col] = np.nan
        t[col] = t[col].fillna(t.groupby("land_cover")[col].transform("median"))

    def grid(col: str) -> np.ndarray:
        out = t[col].to_numpy().reshape(GRID, GRID)
        return out

    for col in ("fuel_density", "fuel_moisture", "elevation"):
        if not np.isfinite(grid(col).astype(float)).all():
            raise ValueError(f"terrain: {col} is not finite after cleaning")

    return Terrain(
        grid("elevation").astype(float),
        grid("fuel_density").astype(float),
        grid("fuel_moisture").astype(float),
        grid("land_cover").astype(str),
        np.zeros((GRID, GRID), dtype=bool),
    )


def load_thermal(report: dict[str, int | str] | None = None) -> pd.DataFrame:
    """Thermal packets as fractions; blank and out-of-range readings are dropped."""
    report = {} if report is None else report
    try:
        p = _read("thermal_packets.csv", report)
    except FileNotFoundError:
        return pd.DataFrame(columns=schemas.COLUMNS["thermal_packets"] + ("value",))
    schemas.validate_packets(p, "thermal_packets")
    value = p.thermal_value.where(p.thermal_unit != "pct", p.thermal_value / 100)
    good = value.between(0, 1)
    report["invalid_readings_dropped"] = int((~good).sum())
    p = p.assign(value=value)[good]
    if not p.value.between(0, 1).all():
        raise ValueError("thermal_packets: cleaned values must lie in [0, 1]")
    return p


def load_weather_packets(report: dict[str, int | str] | None = None) -> pd.DataFrame:
    """Weather packets in m/s; impossible values become missing."""
    report = {} if report is None else report
    try:
        w = _read("weather_packets.csv", report)
    except FileNotFoundError:
        return pd.DataFrame(columns=schemas.COLUMNS["weather_packets"] + ("wind_ms",))
    schemas.validate_packets(w, "weather_packets")
    w["wind_ms"] = w.wind_speed.where(w.speed_unit != "km/h", w.wind_speed / 3.6)
    limits = {"wind_ms": (0, 40), "wind_from_deg": (0, 360), "humidity_pct": (0, 100)}
    for col, (low, high) in limits.items():
        bad = w[col].notna() & ~w[col].between(low, high)
        report[f"{col}_invalid"] = int(bad.sum())
        w.loc[bad, col] = np.nan
    schemas.validate_packets(w, "weather_packets", cleaned=True)
    return w
