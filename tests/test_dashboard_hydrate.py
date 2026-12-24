"""Dashboard backend hydration smoke test (no blank KPIs)."""

from fireline.api import data


def test_summary_has_kpis():
    s = data.summary()
    assert isinstance(s.get("table"), dict) and len(s["table"]) > 0
    assert s.get("ignition") is not None
    assert s.get("blackout_lag") is not None
    for k in ("tests", "feasibility", "model"):
        assert s.get(k) is not None


def test_ignition_endpoint():
    ig = data.ignition()
    assert "transition" in ig
    assert ig["transition"].get("auc") is not None
    assert ig.get("auc") is not None
