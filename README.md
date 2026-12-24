# Fireline

Wildfire spread, crew dispatch and blind-sector burn probabilities on a 64 × 64 grid (100 m cells, 10-minute steps). Runs offline after setup.

## Run
    make setup     # once, needs internet (or a local wheel cache); Python 3.11+
    make check     # tests, a CLI smoke run and the server's --help
    make run       # open http://127.0.0.1:8000
    make boundary  # containment boundary sweep, writes data/containment_boundary.json
    make risk      # ignition-risk map and its validation, writes data/ignition_risk.json
    make eval      # writes artifacts/eval_summary.json and prints the before/after table

## Scope note
`bonus/mission02/` (audio/weights) is bonus material and is out of scope for the core submission; it is not required for `make check` or the benchmark.

## Verification
- `make check` passes: 165 tests passed, 1 skipped (audio optional).
- Leakage audit (`make audit`): every packet has `available_step >= event_step` and `available_step <= checkpoint` for seen/arrived packets; passes for CAL01, BLIND01, BLIND02.
- BLIND01 and BLIND02: forecasts are written but not scored (no truth supplied).
- Ignition: scenario-level transition model AUC 0.845 (36 held-out scenarios) is separate from the held-out 8x8 block index AUC 0.445.

## Documents
`docs/ARCHITECTURE.md` (modules and data flow), `docs/METHODOLOGY.md` (the maths),
`docs/VALIDATION.md` (what each claim rests on), `docs/LIMITATIONS.md`,
`docs/ENGINEERING_AUDIT.md` (weakness, fix, evidence) and
`docs/IMPLEMENTATION_ROADMAP.md`.

## Reproduce
`make data`, `make train`, `make bench`, `make boundary`, `make blackout`, `make band` (BLIND seed range), `make results`, `make eval`. `make bench` runs three cases: standard, stress and a 180-degree wind shift at step 12. `make blackout LAG=30` and `LAG=40` write the lag reports that RESULTS.md reads. The test suite blocks outbound network access with an autouse fixture. All use `SEED=42` by default. `make bench` covers 6 hours; Blackout covers 12, matching the supplied checkpoints.

Pins in `requirements.txt` match the versions in `pyproject.toml` and are tested (`tests/test_packaging.py`): numpy 2.5.5, pandas 3.1.2, pytest 9.2.0, setuptools 80.9.0. The versions in `data/*.json` come from `fireline.meta.run_stamp`.

## Resources and travel
`data/raw/core_reference/resources.csv` is the only source for crew type, base, hub, road and off-road speed, capacity, cooldown and refill time. `validate_resources` raises `ValueError` on a missing column, an unknown crew type, a cell off the grid or a value out of range.

Travel costs road speed on a road cell and off-road speed elsewhere, times up to 1.5 on a steep uphill ghat step. Each cell of line uses one unit of a crew's load, so a crew cannot suppress without limit. Aerial crews drive to their hub when the load is out and refill. Hand and dozer crews (refill time 0 in the sheet) refill on the line and then rest for their cooldown. `Result` reports travel metres, line metres, water cells, refill and rotation counts, and `make bench` prints them.

## Data provenance
| Layer | Source |
|---|---|
| Elevation, fuel density, moisture, cover, weather, packets, CAL01 truth | Supplied synthetic benchmark data |
| Roads, homes (WUI) | Synthetic, added by us |
| Water | Absent |
| Live fuel share | Assumed by land cover |
| Simulated blind sectors | Our engine plus CAL01 sensor noise |

Caveats, also written into `data/provenance.json`:
- No native rasters or vectors are supplied. There is no GeoTIFF DEM, no ESA WorldCover raster, no OSM extract and no shapefile to re-derive the layers from.
- Every layer is a 64 × 64 CSV grid of 100 m cells. Weather is coarse ERA5-like / Open-Meteo-like data snapped to one cell, so the sub-cell gradient is lost.
- Thermal detections are VIIRS/MODIS-like coarse pixels (375–1000 m) mapped to one 100 m cell. A hotspot is not resolved inside a pixel.
- ESA WorldCover cannot separate Shola (montane evergreen) from other forest. One `forest` class covers both.
- The grid has no real-world projection. Cell ids are row-major, row 0 is the south edge (assumed).
- The supplied resource sheet gave unit ids only. Crew types, hubs, speeds and refill times are our assumptions.

`fireline/io/schemas.py` enforces the contract for every supplied table: required columns, 4096 unique cell ids, 0–1 fuel and truth flags, packet arrival not before the event, no duplicate measurement key. `make data` validates first, then audits duplicate rows, nodata sentinels and unit mixes into `data/provenance.json`. A missing raw file logs one warning and uses a deterministic fallback.

## Ignition risk
`make risk` fits a logistic model on the supplied transition table (AUC 0.845 on 36 held-out scenarios) and blends it with road access and seen detections into a cell risk score. `data/ignition_risk.json` also reports the honest limit: on held-out fire detections in unseen 8 x 8 blocks the index scores AUC 0.445, so it ranks sparks, not spread.

## Method
Spread is a Rothermel-inspired cellular automaton, not the Rothermel equations. `fireline.control.feasibility` estimates from one full work cycle per crew whether a ring can be finished before the fire arrives, and writes the verdict into every closing decision. A closable ring gets a full-perimeter arc per unit. When no ring is closable, each unit gets only the ring cells within 30 degrees of the downwind direction, because line behind the fire cannot reduce the final area; those arcs are re-planned when the ring grows or the wind turns. `fireline.control.arrival` turns the 30-minute model into a predicted arrival time per cell and is used for the optional interception plan. The model is a small NumPy network; if `weights.npz` is missing it stops with an error that names `make train`. Blackout is a particle filter.

## Limitations
- Data is synthetic, so nothing here is validated against a real fire.
- The plan does not contain this fire. The six units cut about 56 cells of line in six hours; the feasibility estimate needs 40 cells of ring lined in 15 steps while the fire arrives at step 8. RESULTS.md shows the arithmetic, the verdict and `make boundary`, which finds the spread rate where a line does hold (10 of 10 runs at 0.06 cells per step). Containment is reported with the standard meaning: no burning cell can reach open ground.
- The head-sector plan gives up on closure to cut area. At a near-static fire (0.17 cells per step) it burns more than a naive attack next to the flame: 29 ha against 18 ha.
- The full-visibility band is wind sensitivity, not a confidence interval. The blind-sector band is the range over three filter seeds, also not a confidence interval.
- BLIND01/02 are unscored. Sensor assimilation does not always improve log loss.
- Blackout Brier intervals are bootstrap over held-out cells; the filter-seed spread is a range, not an interval. The dispatch probe covers two held-out CAL01 steps, now over three seeds.

## Uncertainty
`make bench` reports a 95% seed-level interval for each mean over 30 seeds. `make train` reports 95% bootstrap intervals for AUC and Brier, paired against the distance-only model. RESULTS.md prints both. The AUC gain over distance-only is positive in all three held-out regimes (gain interval 0.014 to 0.032), so the rank gain is not noise.
