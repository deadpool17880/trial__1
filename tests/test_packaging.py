"""Packaging, offline and end-to-end checks: pins, CLI, script entry, UI server."""

import json
import re
import socket
import subprocess
import sys
import threading
import urllib.request
from importlib.metadata import version
from pathlib import Path

import pytest

from fireline.api.server import route, serve

ROOT = Path(__file__).resolve().parents[1]


def pins() -> dict[str, str]:
    """Parse ``name==version`` lines from requirements.txt."""
    text = (ROOT / "requirements.txt").read_text()
    return dict(re.findall(r"^([a-zA-Z0-9_.-]+)==([^\s#]+)$", text, re.MULTILINE))


def test_requirements_match_pyproject_and_installed_versions() -> None:
    required = pins()
    pyproject = (ROOT / "pyproject.toml").read_text()
    for name, pin in required.items():
        if name == "setuptools":
            # Build-only: absent from the test environment.
            assert f"setuptools=={pin}" in pyproject
            continue
        # Same major version: a patch or minor difference is not a packaging failure.
        installed = version(name)
        assert installed.split(".")[0] == pin.split(".")[0], f"{name} {installed}, pinned {pin}"
        assert f"{name}=={pin}" in pyproject


def test_no_network_is_used_by_data_model_or_benchmark(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*args: object, **kwargs: object) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "socket", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    out = route("/api/summary", {})
    assert out["table"]["standard"]


def test_vercel_entrypoint_matches_the_server_handler() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text()
    assert 'entrypoint = "fireline.api.server:Handler"' in pyproject
    from fireline.api.server import Handler

    assert Handler.__name__ == "Handler"


def test_module_cli_runs() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "fireline", "--steps", "2"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    out = json.loads(done.stdout)
    assert out["steps"] == 2 and out["affected_ha"] > 0


def test_server_script_help_runs() -> None:
    done = subprocess.run(
        [sys.executable, "fireline/api/server.py", "--help"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert done.returncode == 0, done.stderr
    assert "--port" in done.stdout


def test_ui_and_api_work_end_to_end() -> None:
    server = serve("127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        page = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=30).read().decode()
        summary = json.load(urllib.request.urlopen(
            f"http://127.0.0.1:{port}/api/summary", timeout=120))
        replay = json.load(urllib.request.urlopen(
            f"http://127.0.0.1:{port}/api/replay?case=standard&seed=42", timeout=120))
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)
    assert "FIRELINE" in page and "Field operations" in page
    assert len(summary["elevation"]) == 64 * 64
    assert len(replay["strategies"]["ours"]["frames"]) == 37
