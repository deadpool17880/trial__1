"""Leakage: packet timing, checkpoints and truth invariants."""
import pandas as pd

from scripts.audit_leakage import audit_scenario


def test_audit_leakage_passes_for_all_scenarios() -> None:
    for name in ("CAL01", "BLIND01", "BLIND02"):
        assert audit_scenario(name) == [], audit_scenario(name)


def test_available_step_not_before_event() -> None:
    from fireline.blackout.packets import supplied_feed

    for name in ("CAL01", "BLIND01", "BLIND02"):
        feed = supplied_feed(name, 2)
        assert (feed.thermal.available_step >= feed.thermal.event_step).all()
        assert (feed.weather.available_step >= feed.weather.event_step).all()


def test_no_packet_after_checkpoint() -> None:
    from fireline.blackout.packets import supplied_feed

    for name in ("CAL01", "BLIND01", "BLIND02"):
        feed = supplied_feed(name, 2)
        for step in (20, 40, 60):
            seen = feed.seen(step)
            if len(seen):
                assert (seen.available_step <= step).all()


def test_truth_horizon_flags_binary() -> None:
    truth = pd.read_csv("data/raw/calibration_truth.csv")
    flags = ["burning_now", "affected_now", "new_affected_3", "new_affected_6", "burnable"]
    assert set(pd.unique(truth[flags].to_numpy().ravel())) <= {0, 1}


def test_truth_newly_affected_implies_not_currently_affected() -> None:
    truth = pd.read_csv("data/raw/calibration_truth.csv")
    assert not ((truth.new_affected_6 == 1) & (truth.affected_now == 1)).any()
    assert not ((truth.new_affected_3 == 1) & (truth.affected_now == 1)).any()
    assert not ((truth.new_affected_3 == 1) & (truth.new_affected_6 == 0)).any()
