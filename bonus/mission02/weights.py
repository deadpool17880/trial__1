"""Local weights manifest + downloader for MegaDetector and YOLOv8.

Run before the event (needs network once). Inference code must never
download: it only reads files already present in the weights directory.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import urllib.request

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "data" / "weights"
MANIFEST = Path(__file__).resolve().parents[2] / "bonus" / "mission02" / "weights_manifest.json"


def load_manifest(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    p = path or MANIFEST
    with open(p) as f:
        data = json.load(f)
    return data.get("weights", data if isinstance(data, list) else [])


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def weights_dir(root: Optional[Path] = None) -> Path:
    d = (root or DEFAULT_DIR)
    d.mkdir(parents=True, exist_ok=True)
    return d


def is_present(entry: Dict[str, Any], root: Optional[Path] = None) -> bool:
    p = weights_dir(root) / entry["filename"]
    return p.exists()


def verify(entry: Dict[str, Any], root: Optional[Path] = None) -> Dict[str, Any]:
    p = weights_dir(root) / entry["filename"]
    out = {"name": entry["name"], "path": str(p), "present": p.exists(), "sha256_ok": None, "expected": entry.get("sha256"), "actual": None}
    if not p.exists():
        return out
    actual = sha256_file(p)
    out["actual"] = actual
    exp = entry.get("sha256")
    if exp:
        out["sha256_ok"] = (actual == exp)
    else:
        out["sha256_ok"] = None  # not pinned
    return out


def download(entry: Dict[str, Any], root: Optional[Path] = None, force: bool = False) -> Dict[str, Any]:
    p = weights_dir(root) / entry["filename"]
    if p.exists() and not force:
        res = verify(entry, root)
        res["action"] = "already_present"
        return res
    url = entry.get("url")
    if not url:
        return {"name": entry["name"], "action": "no_url", "present": p.exists()}
    try:
        urllib.request.urlretrieve(url, p)
    except Exception as e:
        return {"name": entry["name"], "action": "download_failed", "error": str(e), "present": p.exists()}
    res = verify(entry, root)
    res["action"] = "downloaded"
    return res


def download_all(root: Optional[Path] = None, force: bool = False) -> List[Dict[str, Any]]:
    results = []
    for e in load_manifest():
        results.append(download(e, root=root, force=force))
    return results


def check_all(root: Optional[Path] = None) -> List[Dict[str, Any]]:
    return [verify(e, root=root) for e in load_manifest()]


def inference_ready(name: str, root: Optional[Path] = None) -> bool:
    """True only if the named weight file is present on disk (no download)."""
    for e in load_manifest():
        if e["name"] == name:
            return is_present(e, root=root)
    return False
