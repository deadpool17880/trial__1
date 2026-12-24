# Validation

Current numbers, test status and unverified items are in [VERIFICATION.md](../VERIFICATION.md). Full tables are in [RESULTS.md](../RESULTS.md).

- Planner claims rest on `make bench` (30 paired seeds) and `make boundary` (10 seeds per rate).
- Forecast claims rest on `make blackout` at lags 20, 30 and 40. BLIND01 and BLIND02 are unscored.
- Causality rests on `scripts/audit_leakage.py` and `tests/test_audit.py`.
- All data is synthetic.
