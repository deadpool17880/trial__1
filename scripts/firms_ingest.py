"""FIRMS ingestion CLI. Usage: python scripts/firms_ingest.py [--days N] [--bbox w,s,e,n]"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fireline.io.firms import ingest  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=1)
    ap.add_argument("--bbox", default="76.0,11.0,77.0,11.8")
    args = ap.parse_args()
    bbox = tuple(float(x) for x in args.bbox.split(","))
    df, src = ingest(bbox=bbox, days=args.days)
    print(f"source={src} rows={len(df)}")
    print(df.head().to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
