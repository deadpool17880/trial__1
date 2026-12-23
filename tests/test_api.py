"""API contract."""

import pytest

from fireline.api.server import route


def test_replay_matches_contract() -> None:
    out = route("/api/replay", {"case": "standard", "seed": "42"})
    for run in out["strategies"].values():
        assert len(run["frames"]) == 37 and len(run["frames"][0]) == 4096
    decisions = out["strategies"]["ours"]["decisions"]
    assert decisions and all(d["reason"] for d in decisions)


def test_table_matches_benchmark_file() -> None:
    out = route("/api/summary", {})
    assert [r[0] for r in out["table"]["standard"]] == ["none", "naive", "ours"]


def test_bad_request_is_rejected() -> None:
    with pytest.raises(ValueError):
        route("/api/blind", {"sector": "../x", "step": "0"})
