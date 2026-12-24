"""Audit: leakage, checkpoint gating and truth targets."""

from scripts.audit_leakage import audit_scenario


def test_audit_leakage_passes_for_all_scenarios() -> None:
    for name in ("CAL01", "BLIND01", "BLIND02"):
        assert audit_scenario(name) == [], audit_scenario(name)
