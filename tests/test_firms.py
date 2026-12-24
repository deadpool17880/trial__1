"""FIRMS ingestion smoke tests (offline)."""

import os
from pathlib import Path

import pandas as pd

from fireline.io.firms import ingest, validate_schema, validate_bounds, offline_fixture, NILGIRIS_BBOX


def test_offline_fixture_fallback():
    # Ensure no key
    os.environ.pop("FIRMS_MAP_KEY", None)
    df, src = ingest()
    assert src in ("cache", "fixture")
    assert len(df) >= 1
    validate_schema(df)


def test_schema_check():
    df = pd.DataFrame({"latitude": [11.0], "longitude": [76.0]})
    try:
        validate_schema(df)
        raised = False
    except ValueError:
        raised = True
    assert raised


def test_bounds_check():
    df = offline_fixture()
    # out of bounds copy
    bad = df.copy()
    bad["latitude"] = 0.0
    try:
        validate_bounds(bad)
        raised = False
    except ValueError:
        raised = True
    assert raised


def test_cache_roundtrip(tmp_path):
    df, src = ingest(root=tmp_path)
    assert src == "fixture"
    # second call should hit cache? fixture path exists; source fixture or cache
    df2, src2 = ingest(root=tmp_path)
    assert len(df2) == len(df)
