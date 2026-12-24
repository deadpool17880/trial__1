"""FIRMS ingestion: key-gated, cached, validated, offline-fallback."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional, Tuple

import pandas as pd

REQUIRED_COLUMNS = ["latitude", "longitude", "acq_date", "acq_time", "confidence", "frp"]
OPTIONAL_COLUMNS = ["bright_ti4", "scan", "track", "satellite", "instrument", "daynight"]
NILGIRIS_BBOX = (76.0, 11.0, 77.0, 11.8)  # west, south, east, north


def cache_dir(root: Optional[Path] = None) -> Path:
    if root is None:
        root = Path(__file__).resolve().parents[2]
    d = root / "data" / "firms"
    d.mkdir(parents=True, exist_ok=True)
    return d


def fixture_path(root: Optional[Path] = None) -> Path:
    return cache_dir(root) / "fixture_firms.csv"


def validate_schema(df: pd.DataFrame) -> None:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"FIRMS schema missing columns: {missing}")


def validate_bounds(df: pd.DataFrame, bbox: Tuple[float, float, float, float] = NILGIRIS_BBOX) -> None:
    w, s, e, n = bbox
    if df.empty:
        return
    if not ((df["latitude"] >= s - 0.5) & (df["latitude"] <= n + 0.5)).all():
        raise ValueError("FIRMS latitude out of bounds")
    if not ((df["longitude"] >= w - 0.5) & (df["longitude"] <= e + 0.5)).all():
        raise ValueError("FIRMS longitude out of bounds")


def read_cached(path: Path) -> Optional[pd.DataFrame]:
    if not path.exists():
        return None
    try:
        df = pd.read_csv(path)
        validate_schema(df)
        return df
    except Exception:
        return None


def offline_fixture() -> pd.DataFrame:
    p = fixture_path()
    if p.exists():
        df = pd.read_csv(p)
        validate_schema(df)
        return df
    # Built-in minimal deterministic fixture
    rows = [
        {"latitude": 11.4, "longitude": 76.7, "acq_date": "2026-01-01", "acq_time": "0500", "confidence": "high", "frp": 12.5},
        {"latitude": 11.35, "longitude": 76.65, "acq_date": "2026-01-01", "acq_time": "0510", "confidence": "nominal", "frp": 4.0},
    ]
    return pd.DataFrame(rows, columns=REQUIRED_COLUMNS)


def write_fixture_if_missing(root: Optional[Path] = None) -> Path:
    p = fixture_path(root)
    if not p.exists():
        df = offline_fixture()
        p.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(p, index=False)
    return p


def ingest(bbox: Tuple[float, float, float, float] = NILGIRIS_BBOX, days: int = 1, key: Optional[str] = None, root: Optional[Path] = None) -> Tuple[pd.DataFrame, str]:
    """Return (dataframe, source) where source in {live, cache, fixture}."""
    if key is None:
        key = os.environ.get("FIRMS_MAP_KEY")
    cd = cache_dir(root)
    west, south, east, north = bbox
    cache_file = cd / f"firms_{west}_{south}_{east}_{north}_{days}d.csv"
    # Try live if key present
    if key:
        try:
            import urllib.request

            url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/VIIRS_SNPP_NRT/{west},{south},{east},{north}/{days}"
            with urllib.request.urlopen(url, timeout=10) as resp:
                text = resp.read().decode("utf-8")
            from io import StringIO

            df = pd.read_csv(StringIO(text))
            validate_schema(df)
            validate_bounds(df, bbox)
            df.to_csv(cache_file, index=False)
            return df, "live"
        except Exception:
            pass
    # Try cache
    cached = read_cached(cache_file)
    if cached is not None:
        try:
            validate_bounds(cached, bbox)
            return cached, "cache"
        except Exception:
            pass
    # Fixture fallback
    write_fixture_if_missing(root)
    df = read_cached(fixture_path(root))
    if df is None:
        df = offline_fixture()
    validate_schema(df)
    return df, "fixture"


if __name__ == "__main__":
    df, src = ingest()
    print(f"source={src} rows={len(df)}")
    print(df.head().to_string(index=False))
