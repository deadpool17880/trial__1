"""Strict schemas for every supplied CSV.

Each validator raises ``ValueError`` on a defect. ``audit_raw`` collects the
defects that the cleaner repairs on purpose (duplicates, sentinels, missing
values) so ``data/provenance.json`` can list them.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from ..physics.config import GRID

LOG = logging.getLogger("fireline.io")

COLUMNS = {
    "terrain": (
        "cell_id", "x_m", "y_m", "elevation", "elevation_unit",
        "fuel_density", "fuel_moisture", "land_cover",
    ),
    "weather_packets": (
        "scenario_id", "packet_id", "station_id", "event_step", "available_step",
        "x_m", "y_m", "wind_speed", "speed_unit", "wind_from_deg", "temp_c",
        "humidity_pct",
    ),
    "thermal_packets": (
        "scenario_id", "packet_id", "source_id", "cell_id", "event_step",
        "available_step", "thermal_value", "thermal_unit", "quality_hint",
    ),
    "calibration_truth": (
        "scenario_id", "cutoff_step", "cell_id", "burning_now", "affected_now",
        "new_affected_3", "new_affected_6", "burnable",
    ),
    "historical_transitions": (
        "scenario_id", "fuel_density", "moisture", "slope_deg",
        "wind_toward_target_ms", "distance_m", "ignited_next_step",
    ),
    "resources": (
        "unit_id", "crew_type", "start_cell", "hub_cell", "road_speed_m_per_min",
        "offroad_speed_m_per_min", "capacity_cells", "cooldown_min", "refill_min",
    ),
}
"""Required columns, in order, per table."""

NODATA = (-999.0, -9999.0)
"""Sentinel values that mean "no reading" and must be masked before a range check."""


def require_columns(frame: pd.DataFrame, name: str) -> None:
    """Raise when a column is missing or comes in a different order."""
    want = COLUMNS[name]
    missing = [c for c in want if c not in frame.columns]
    if missing:
        raise ValueError(f"{name}: missing columns {missing}")
    if list(frame.columns[: len(want)]) != list(want):
        raise ValueError(f"{name}: columns out of order, expected {want}")


def require_cells(frame: pd.DataFrame, name: str, per_cell: int = 1) -> None:
    """Raise unless every one of the 4096 cell ids appears exactly ``per_cell`` times."""
    if "cell_id" not in frame.columns:
        raise ValueError(f"{name}: no cell_id column")
    ids = frame.cell_id.astype(str)
    wanted = {f"C{i:04d}" for i in range(GRID * GRID)}
    if not set(ids) <= wanted:
        raise ValueError(f"{name}: cell ids outside C0000..C{GRID * GRID - 1:04d}")
    counts = ids.value_counts()
    if len(counts) != GRID * GRID or (counts != per_cell).any():
        raise ValueError(f"{name}: each cell needs exactly {per_cell} row(s)")


def masked(frame: pd.DataFrame, column: str) -> pd.Series:
    """``column`` with nodata sentinels replaced by NaN."""
    return frame[column].where(~frame[column].isin(NODATA))


def check_range(frame: pd.DataFrame, name: str, limits: dict[str, tuple[float, float]]) -> None:
    """Raise when a finite value that is not a nodata sentinel lies outside its range."""
    for column, (low, high) in limits.items():
        values = masked(frame, column)
        bad = values.notna() & ~values.between(low, high)
        if bad.any():
            raise ValueError(
                f"{name}: {column} has values outside {low}..{high} "
                f"(rows {np.flatnonzero(bad)[:5].tolist()})"
            )


def no_nan(frame: pd.DataFrame, name: str, allow: tuple[str, ...] = ()) -> None:
    """Raise when a column that must be complete has a NaN."""
    for column in COLUMNS[name]:
        if column in allow or column not in frame.columns:
            continue
        if frame[column].isna().any():
            raise ValueError(f"{name}: {column} has missing values")


def require_finite(
    frame: pd.DataFrame, name: str, columns: tuple[str, ...], allow_missing: tuple[str, ...] = ()
) -> None:
    """Raise on NaN or infinite values in columns that must hold real numbers.

    ``check_range`` cannot catch these: a NaN fails every comparison, so an
    out-of-range test on a NaN is silently false.
    """
    for column in columns:
        values = pd.to_numeric(frame[column], errors="coerce")
        if column not in allow_missing and values.isna().any():
            raise ValueError(f"{name}: {column} has missing or non-numeric values")
        if not np.isfinite(values.dropna().to_numpy(dtype=float)).all():
            raise ValueError(f"{name}: {column} has infinite values")


def no_duplicate_timestamps(frame: pd.DataFrame, name: str, keys: tuple[str, ...]) -> None:
    """Raise on a repeated measurement key, which would double-count a reading."""
    dups = frame.duplicated(list(keys))
    if dups.any():
        raise ValueError(f"{name}: {int(dups.sum())} duplicate rows on {keys}")


def validate_terrain(frame: pd.DataFrame) -> None:
    """One row per cell, metric elevation, 0-1 fuel, known cover classes."""
    require_columns(frame, "terrain")
    if frame.cell_id.duplicated().any():
        raise ValueError("terrain: duplicate cell_id")
    require_cells(frame, "terrain")
    if not set(frame.elevation_unit.str.lower()) <= {"m", "ft"}:
        raise ValueError("terrain: elevation_unit must be m or ft")
    require_finite(frame, "terrain", ("x_m", "y_m", "elevation"))
    if (frame.elevation <= 0).any():
        raise ValueError("terrain: elevation must be positive")
    check_range(frame, "terrain", {"fuel_density": (0, 1), "fuel_moisture": (0, 1)})
    if not set(frame.land_cover.astype(str)) <= {"forest", "shrub", "grass", "rock"}:
        raise ValueError("terrain: unknown land_cover class")


def validate_packets(frame: pd.DataFrame, name: str, cleaned: bool = False) -> None:
    """Packets: in-bounds cells, arrival not before the event, plausible values.

    Raw packets may hold nodata sentinels (-999) and wrap artefacts (721 deg).
    The cleaner masks those, so ``cleaned=True`` enforces the strict ranges on
    the table the simulation actually consumes.
    """
    require_columns(frame, name)
    limits = {"event_step": (0, 10_000), "available_step": (0, 10_000)}
    if name == "weather_packets":
        direction, humidity = ((0, 360), (0, 100)) if cleaned else ((-1000, 1000), (-1000, 200))
        limits |= {"x_m": (0, 10_000), "y_m": (0, 10_000),
                   "wind_from_deg": direction, "humidity_pct": humidity}
    else:
        known = set(frame.cell_id.astype(str))
        wanted = {f"C{i:04d}" for i in range(GRID * GRID)}
        if not known <= wanted:
            raise ValueError(f"{name}: cell ids outside the 64 x 64 grid")
    check_range(frame, name, limits)
    late = frame.available_step < frame.event_step
    if late.any():
        raise ValueError(f"{name}: {int(late.sum())} packets arrive before their event")
    if "speed_unit" in frame.columns:
        units = frame.speed_unit
        if units.isna().any():
            raise ValueError(f"{name}: every row needs a wind speed_unit")
        if not set(units.str.lower()) <= {"m/s", "km/h"}:
            raise ValueError(f"{name}: wind speed_unit must be m/s or km/h")
    if "thermal_unit" in frame.columns:
        if not set(frame.thermal_unit.dropna().str.lower()) <= {"fraction", "pct"}:
            raise ValueError(f"{name}: thermal_unit must be fraction or pct")


def validate_truth(frame: pd.DataFrame) -> None:
    """CAL01 truth: 4096 cells per checkpoint, 0/1 flags, no duplicate key."""
    require_columns(frame, "calibration_truth")
    no_duplicate_timestamps(frame, "calibration_truth", ("scenario_id", "cutoff_step", "cell_id"))
    require_cells(frame, "calibration_truth", per_cell=frame.cutoff_step.nunique())
    check_range(frame, "calibration_truth", {"cutoff_step": (0, 10_000)})
    flags = ["burning_now", "affected_now", "new_affected_3", "new_affected_6", "burnable"]
    if not set(np.unique(frame[flags].to_numpy())) <= {0, 1}:
        raise ValueError("calibration_truth: flags must be 0 or 1")


def validate_transitions(frame: pd.DataFrame) -> None:
    """Training transitions: ranges hold, moisture gaps are allowed, no duplicate row."""
    require_columns(frame, "historical_transitions")
    require_finite(frame, "historical_transitions", (
        "scenario_id", "fuel_density", "slope_deg", "wind_toward_target_ms",
        "distance_m", "ignited_next_step",
    ))
    check_range(frame, "historical_transitions", {
        "scenario_id": (0, 10_000), "fuel_density": (0, 1), "moisture": (0, 1),
        "slope_deg": (-90, 90), "wind_toward_target_ms": (-60, 60),
        "distance_m": (0, 10_000), "ignited_next_step": (0, 1),
    })
    no_duplicate_timestamps(frame, "historical_transitions", COLUMNS["historical_transitions"])


def audit_raw(raw: Path) -> dict:
    """Count the defects in the supplied files without changing them."""
    def read(rel: str) -> pd.DataFrame:
        return pd.read_csv(raw / rel)

    terrain = read("core_reference/terrain.csv")
    weather = read("core_reference/weather.csv")
    packets = read("weather_packets.csv")
    thermal = read("thermal_packets.csv")
    truth = read("calibration_truth.csv")
    transitions = read("core_reference/historical_transitions.csv")
    resources = read("core_reference/resources.csv")
    return {
        "rows": {"terrain": len(terrain), "weather": len(weather),
                 "weather_packets": len(packets), "thermal_packets": len(thermal),
                 "calibration_truth": len(truth),
                 "historical_transitions": len(transitions), "resources": len(resources)},
        "duplicate_rows": {"terrain": int(terrain.duplicated().sum()),
                           "weather": int(weather.duplicated().sum()),
                           "weather_packets": int(packets.duplicated().sum()),
                           "thermal_packets": int(thermal.duplicated().sum()),
                           "historical_transitions": int(transitions.duplicated().sum())},
        "missing_values": {"weather": int(weather.isna().sum().sum()),
                           "historical_transitions": int(transitions.isna().sum().sum()),
                           "calibration_truth": int(truth.isna().sum().sum())},
        "nodata_sentinels": {"terrain_fuel": int(terrain[["fuel_density", "fuel_moisture"]]
                                                 .isin(NODATA).sum().sum())},
        "masked_by_cleaner": {
            "wind_from_deg_outside_0_360": int((packets.wind_from_deg.notna()
                                                & ~packets.wind_from_deg.between(0, 360)).sum()),
            "humidity_outside_0_100": int((packets.humidity_pct.notna()
                                           & ~packets.humidity_pct.between(0, 100)).sum()),
            "thermal_outside_0_1": int((thermal.thermal_value.notna()
                                        & ~thermal.thermal_value.between(0, 100)).sum()),
        },
        "unit_mixes": {"terrain_elevation": sorted(terrain.elevation_unit.unique().tolist()),
                       "weather_speed": sorted(weather.speed_unit.dropna().unique().tolist()),
                       "thermal": sorted(thermal.thermal_unit.dropna().unique().tolist())},
        "resources": {"units": int(len(resources)),
                      "crew_types": sorted(resources.crew_type.unique().tolist()),
                      "note": "the supplied sheet gave unit ids only; types and rates are assumed"},
    }
