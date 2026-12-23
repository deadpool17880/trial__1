"""``make data``: clean, calibrate-check and write the provenance report."""

import hashlib
import json

from ..meta import run_stamp
from ..physics.config import SpreadConfig
from .calibrate import FIT_STEPS, HELD_STEPS, evaluate
from .clean import RAW, load_terrain, load_thermal, load_weather_packets


def main() -> None:
    """Write ``data/provenance.json``."""
    reports: dict[str, dict[str, int]] = {"terrain": {}, "thermal": {}, "weather": {}}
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
    result = {
        "layers": layers,
        "cleaning": reports,
        "sha256": {str(f.relative_to(RAW)): hashlib.sha256(f.read_bytes()).hexdigest()
                   for f in sorted(RAW.rglob("*.csv"))},
        "cal01_fit": {"fit_steps": FIT_STEPS, "held_out_steps": HELD_STEPS,
                      "by_step": evaluate(SpreadConfig())},
        "stamp": run_stamp(),
    }
    (RAW.parent / "provenance.json").write_text(json.dumps(result, indent=2))
    print(json.dumps({"cleaning": reports, "cal01": result["cal01_fit"]["by_step"]}))


if __name__ == "__main__":
    main()
