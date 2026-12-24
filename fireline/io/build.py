"""``make data``: clean, validate, audit and write the provenance report."""

import hashlib
import json
from pathlib import Path

import pandas as pd

from ..meta import run_stamp
from ..physics.config import SpreadConfig
from . import schemas
from .calibrate import FIT_STEPS, HELD_STEPS, evaluate
from .clean import RAW, load_terrain, load_thermal, load_weather_packets


def caveats() -> list[str]:
    """Honest statements about what the supplied archive can and cannot support."""
    return [
        "No native rasters or vectors: no GeoTIFF DEM, no ESA WorldCover raster, no OSM extract, no shapefile.",
        "Every layer is a 64 x 64 CSV grid of 100 m cells; the real landscape is finer than that.",
        "Weather is a coarse ERA5-like / Open-Meteo-like grid, snapped to one cell; the sub-cell gradient is lost.",
        "Thermal detections are VIIRS/MODIS-like coarse pixels (375-1000 m) mapped to one 100 m cell, so hotspots are not resolved.",
        "ESA WorldCover cannot separate Shola (montane evergreen) from other forest: one 'forest' class covers both.",
        "Roads and homes (WUI) are synthetic. Water is absent, so all cells are burnable there.",
        "The grid has no real-world projection. Cell ids are row-major; row 0 is the south edge.",
        "The supplied resource sheet gave unit ids only. Crew types, hubs, speeds and refill times are our assumptions.",
    ]


def missing_layers() -> dict[str, bool]:
    """Machine-readable flags for what the supplied archive does not contain."""
    return {
        "synthetic_data": True,
        "no_geotiff_dem": True,
        "no_crs": True,
        "no_osm_roads": True,
        "no_water_layer": True,
        "shola_not_separated": True,
        "coarse_weather": True,
    }


def validate_supplied() -> dict:
    """Run the strict validators over the raw tables and return the audit counts."""
    truth = pd.read_csv(RAW / "calibration_truth.csv")
    transitions = pd.read_csv(RAW / "core_reference/historical_transitions.csv").drop_duplicates()
    resources = pd.read_csv(RAW / "core_reference/resources.csv")
    schemas.validate_truth(truth)
    schemas.validate_transitions(transitions)
    from ..control.crews import validate_resources

    validate_resources(resources)
    return schemas.audit_raw(RAW)


def main() -> None:
    """Write ``data/provenance.json``."""
    reports: dict[str, dict] = {"terrain": {}, "thermal": {}, "weather": {}}
    load_terrain(reports["terrain"])
    load_thermal(reports["thermal"])
    load_weather_packets(reports["weather"])
    layers = {
        name: "supplied (synthetic benchmark data)"
        for name in ("elevation", "fuel_density", "fuel_moisture", "land_cover",
                     "weather", "thermal_packets", "calibration_truth")
    }
    layers |= {"roads": "synthetic, added by us", "wui": "synthetic, added by us",
               "water": "absent: all False", "live_fuel": "assumed by land cover"}
    audit = validate_supplied()
    result = {
        "layers": layers,
        "flags": missing_layers(),
        "caveats": caveats(),
        "cleaning": reports,
        "raw_audit": audit,
        "sha256": {str(f.relative_to(RAW)): hashlib.sha256(f.read_bytes()).hexdigest()
                   for f in sorted(RAW.rglob("*.csv"))},
        "cal01_fit": {"fit_steps": FIT_STEPS, "held_out_steps": HELD_STEPS,
                      "by_step": evaluate(SpreadConfig())},
        "stamp": run_stamp(),
    }
    Path(RAW.parent / "provenance.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({"cleaning": reports, "audit": audit,
                      "cal01": result["cal01_fit"]["by_step"]}, indent=2))


if __name__ == "__main__":
    main()
