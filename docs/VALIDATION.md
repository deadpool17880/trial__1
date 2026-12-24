# Validation Summary

This file summarizes validation claims for the offline **Fireline** submission (`64 x 64` grid, `100 m` cells, `10-minute` steps).

## 1. Validation Overview

Validation splits into four independent axes:

- Code and data integrity: leakage audit, checkpoint gating, grid bounds.
- Model quality: scenario-level AUC and held-out spatial block AUC.
- Control quality: burned-area reduction vs baselines, containment counts.
- Packaging: dependencies, entry points, offline execution.

Each claim below is tagged as one of: verified by execution, verified by inspection, reported by a prior experiment, not tested, or not available.

## 2. Validation Environment

- Python: 3.12.3 (only version tested; 3.13 not tested).
- OS: Linux x86_64.
- Dependencies: numpy 2.5.5, pandas 3.1.2, pytest 9.2.0, setuptools 80.9.0.
- Install: `python -m venv .venv && .venv/bin/python -m pip install -r requirements.txt`.
- Entry points: `fireline = "fireline.__main__:main"`, `fireline-serve = "fireline.api.server:main"`.

## 3. Dataset Validation

- Grid: 64 x 64 cells, 100 m per cell, row-major, row 0 = south edge.
- Time resolution: 10-minute steps.
- All layers are synthetic. No real-world GIS, water, or CRS data exists.
- Missing layers: water, CRS/projection, native DEM raster, OSM roads, building/WUI layer.
- Thermal sensing: VIIRS/MODIS-like coarse pixels (375-1000 m) mapped to single 100 m cells.
- Shola and other forest share one class.

## 4. Data Leakage Validation

- `scripts/audit_leakage.py` checks `available_step >= event_step` and `available_step <= checkpoint`.
- Covers CAL01, BLIND01, BLIND02 at lags 20, 30, 40.
- Also checks: minimum sensor lag, future-packet exclusion, grid bounds, duplicate truth keys, binary horizon flags, burning-implies-affected.
- Newly affected implies affected now (corrected assertion; previously a no-op).
- Result: audit passed for all scenarios at all tested lags.
- Limitation: packet timing only; feature-generation leakage is not fully audited.

## 5. Model Validation

- Scenario-level transition AUC: 0.845 (36 held-out scenarios).
- Held-out 8 x 8 spatial block index AUC: 0.470.
- These are different metrics and are reported separately.
- The index ranks sparks, not spread.

## 6. Control Validation

- No-action baseline vs naive vs Fireline on 30 paired seeds:
  - standard: 1009 / 965 / 769 ha.
  - stress: 1132 / 1027 / 996 ha.
  - wind_shift_180: 1033 / 1007 / 781 ha.
- Containment: 0/30 in every reported scenario.
- Boundary sweep (10 seeds per rate): 10/10 at 0.06 cells/step, 5/10 at 0.17, 2/10 at 0.32, 0/10 at 0.45 and above.
- Near-static planner can burn more than naive (27 vs 18 ha at 0.17 cells/step).
- Assimilation gate never triggers on CAL01 (max conflict 0.59 vs 0.6 threshold).

## 7. Blind Dataset Status

- BLIND01 and BLIND02 have no truth and are unscored.
- Outputs are schema-checked only.

## 8. Packaging Validation

- requirements.txt and pyproject.toml pins match (numpy 2.5.5, pandas 3.1.2, pytest 9.2.0, setuptools 80.9.0).
- test_packaging.py covers consistency, versions, network isolation, CLI, server help, UI/API.
- `make check` passed: 167 tests passed, 1 skipped; audit passed; CLI and server help OK.

## 9. Offline Validation

- CLI help, dataset loading, benchmark, model, and API startup run without network after install.
- No network calls in core simulation path.

## 10. Test Execution Results

- Genuine pytest: 167 passed, 0 failed, 1 skipped (audio optional).
- make check: passed.
- make eval: passed; wrote artifacts/eval_summary.json.
- Logs: verification/pytest.log, verification/make-check.log, verification/make-eval.log.

## 11. Known Failures and Limitations

- 0/30 containment in all reported scenarios.
- Assimilation gate has no demonstrated benefit.
- Python 3.13 not tested.
- No real-world validation; all data synthetic.
- BLIND01/BLIND02 unscored.

## 12. Reproducibility Instructions

1. python3.12 -m venv .venv
2. .venv/bin/python -m pip install -r requirements.txt
3. .venv/bin/python -m pytest -v
4. make check
5. make eval
6. .venv/bin/python scripts/verification.py
