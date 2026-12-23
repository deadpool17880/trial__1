"""Cleaning, strict schemas, arrival-time honesty and the CAL01 fit."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fireline.io import clean, schemas
from fireline.io.calibrate import evaluate
from fireline.io.clean import cell_index, load_terrain, load_thermal, load_weather_packets
from fireline.io.series import series_from_packets
from fireline.physics.config import SpreadConfig

TRUTH = Path("data/raw/calibration_truth.csv")
TRANSITIONS = Path("data/raw/core_reference/historical_transitions.csv")
TERRAIN = Path("data/raw/core_reference/terrain.csv")


def test_cell_ids_are_row_major() -> None:
    assert cell_index("C2015") == (31, 31)
    assert cell_index("C0064") == (1, 0)


def test_terrain_is_complete_and_metric() -> None:
    report: dict[str, int] = {}
    terrain = load_terrain(report)
    assert report["duplicates_removed"] == 90 and report["feet_converted"] > 0
    assert report["fuel_density_imputed"] > 0  # the -999 sentinels are masked
    assert 1400 < terrain.elevation.min() < terrain.elevation.max() < 2400
    assert terrain.elevation.shape == terrain.fuel_density.shape == (64, 64)


def test_thermal_values_are_fractions() -> None:
    assert load_thermal({}).value.between(0, 1).all()


def test_packets_not_yet_arrived_are_invisible() -> None:
    packets = load_weather_packets({})
    seen = series_from_packets(packets, "CAL01", 30, as_of=30)
    tampered = packets.copy()
    tampered.loc[tampered.available_step > 30, ["wind_ms", "wind_from_deg"]] = [39.0, 1.0]
    assert series_from_packets(tampered, "CAL01", 30, as_of=30) == seen


def test_held_out_cal01_checkpoints_stay_close() -> None:
    result = evaluate(SpreadConfig(), seeds=2)
    assert np.mean([result[s]["iou"] for s in (54, 66)]) > 0.6


def test_terrain_schema_rejects_missing_column_and_bad_cells() -> None:
    frame = pd.read_csv(TERRAIN).drop_duplicates().sort_values("cell_id").reset_index(drop=True)
    with pytest.raises(ValueError, match="missing columns"):
        schemas.validate_terrain(frame.drop(columns=["land_cover"]))
    short = frame.iloc[:-1]
    with pytest.raises(ValueError, match="each cell needs"):
        schemas.validate_terrain(short)
    duplicated = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate cell_id"):
        schemas.validate_terrain(duplicated)


def test_terrain_schema_rejects_out_of_range_fuel() -> None:
    frame = pd.read_csv(TERRAIN).drop_duplicates().sort_values("cell_id").reset_index(drop=True)
    frame.loc[0, "fuel_density"] = 1.5
    with pytest.raises(ValueError, match="outside 0..1"):
        schemas.validate_terrain(frame)
    frame.loc[0, "fuel_density"] = -999.0  # a nodata sentinel, not a value
    schemas.validate_terrain(frame)


def test_terrain_schema_rejects_nan_and_infinite_values() -> None:
    frame = pd.read_csv(TERRAIN).drop_duplicates().sort_values("cell_id").reset_index(drop=True)
    frame.loc[0, "elevation"] = np.nan
    with pytest.raises(ValueError, match="missing or non-numeric"):
        schemas.validate_terrain(frame)
    frame.loc[0, "elevation"] = np.inf
    with pytest.raises(ValueError, match="infinite"):
        schemas.validate_terrain(frame)


def test_transitions_schema_rejects_a_nan_outside_moisture() -> None:
    frame = pd.read_csv(TRANSITIONS).drop_duplicates()
    frame.loc[0, "fuel_density"] = np.nan
    with pytest.raises(ValueError, match="missing or non-numeric"):
        schemas.validate_transitions(frame)


def test_weather_packet_without_a_speed_unit_is_rejected() -> None:
    frame = load_weather_packets({})
    frame.loc[0, "speed_unit"] = np.nan
    with pytest.raises(ValueError, match="speed_unit"):
        schemas.validate_packets(frame, "weather_packets", cleaned=True)


def test_truth_schema_rejects_duplicate_timestamps_and_bad_flags() -> None:
    frame = pd.read_csv(TRUTH)
    schemas.validate_truth(frame)
    with pytest.raises(ValueError, match="duplicate rows"):
        schemas.validate_truth(pd.concat([frame, frame.iloc[[0]]], ignore_index=True))
    frame.loc[0, "affected_now"] = 2
    with pytest.raises(ValueError, match="flags must be 0 or 1"):
        schemas.validate_truth(frame)


def test_transitions_schema_accepts_missing_moisture_but_not_impossible_values() -> None:
    frame = pd.read_csv(TRANSITIONS).drop_duplicates()
    assert frame.moisture.isna().any()
    schemas.validate_transitions(frame)
    frame.loc[0, "fuel_density"] = -1.0
    with pytest.raises(ValueError, match="outside 0..1"):
        schemas.validate_transitions(frame)


def test_packets_schema_rejects_a_packet_that_arrives_before_its_event() -> None:
    frame = load_weather_packets({})
    schemas.validate_packets(frame, "weather_packets")
    frame.loc[0, "event_step"] = 5
    frame.loc[0, "available_step"] = 0
    with pytest.raises(ValueError, match="arrive before their event"):
        schemas.validate_packets(frame, "weather_packets")


def test_missing_terrain_falls_back_deterministically(tmp_path, monkeypatch, caplog) -> None:
    monkeypatch.setattr(clean, "RAW", tmp_path)
    with caplog.at_level("WARNING", logger="fireline.io"):
        first = load_terrain({})
    assert any("raw source missing" in r.message for r in caplog.records)
    second = load_terrain({})
    np.testing.assert_array_equal(first.elevation, second.elevation)
    assert first.elevation.shape == (64, 64) and first.fuel_density.shape == (64, 64)


def test_raw_audit_reports_the_known_defects() -> None:
    audit = schemas.audit_raw(clean.RAW)
    assert audit["rows"]["resources"] == 6
    assert audit["duplicate_rows"]["historical_transitions"] > 0
    assert audit["missing_values"]["historical_transitions"] > 0
    assert "ft" in audit["unit_mixes"]["terrain_elevation"]
