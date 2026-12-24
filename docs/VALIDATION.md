# Validation Summary

This file summarizes validation claims for the offline **Fireline** submission (`64 x 64` grid, `100 m` cells, `10-minute` steps).

## Authoritative Artifacts
- Full verification & test execution notes: `VERIFICATION.md`
- Benchmark & blackout metrics: `RESULTS.md` and `artifacts/eval_summary.json`
- Provenance & synthetic data caveats: `data/provenance.json` and `docs/LIMITATIONS.md`

## Key Boundaries
- **Scope:** `bonus/mission02/` is out-of-scope bonus material and not required for core evaluation.
- **Blind horizons:** `BLIND01` and `BLIND02` outputs are schema-checked and unscored where ground truth is absent.
- **Ignition metrics:** Report scenario-level transition AUC (`0.845`) separately from unseen `8x8` block index AUC (`0.445`).
