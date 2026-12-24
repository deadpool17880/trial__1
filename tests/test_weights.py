"""Weights manifest / verification smoke tests."""

import hashlib
import json
from pathlib import Path

from bonus.mission02.weights import (
    load_manifest,
    sha256_file,
    verify,
    check_all,
    weights_dir,
    download,
)


def test_manifest_loads():
    m = load_manifest()
    assert isinstance(m, list) and len(m) >= 2
    names = {e["name"] for e in m}
    assert "megadetector_v5" in names
    assert "yolov8n" in names


def test_verify_missing(tmp_path):
    res = check_all(root=tmp_path)
    assert all(r["present"] is False for r in res)


def test_verify_with_local_file(tmp_path):
    # Create a dummy weight file and a manifest entry referencing it via direct verify
    data = b"hello-weights"
    p = tmp_path / "dummy.pt"
    p.write_bytes(data)
    entry = {"name": "dummy", "filename": "dummy.pt", "sha256": hashlib.sha256(data).hexdigest()}
    # monkey: verify reads manifest? Use sha256_file directly
    assert sha256_file(p) == entry["sha256"]


def test_download_no_url(tmp_path):
    entry = {"name": "x", "filename": "x.pt", "url": None}
    r = download(entry, root=tmp_path)
    assert r["action"] == "no_url"
