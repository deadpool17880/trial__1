"""Cleaning, arrival-time honesty and the CAL01 fit."""

import numpy as np

from fireline.io.calibrate import evaluate
from fireline.io.clean import cell_index, load_terrain, load_thermal, load_weather_packets
from fireline.io.series import series_from_packets
from fireline.physics.config import SpreadConfig


def test_cell_ids_are_row_major() -> None:
    assert cell_index("C2015") == (31, 31)
    assert cell_index("C0064") == (1, 0)


def test_terrain_is_complete_and_metric() -> None:
    report: dict[str, int] = {}
    terrain = load_terrain(report)
    assert report["duplicates_removed"] == 90 and report["feet_converted"] > 0
    assert 1400 < terrain.elevation.min() < terrain.elevation.max() < 2400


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
