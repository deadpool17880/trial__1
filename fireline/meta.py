"""Version and commit stamps for every artefact."""

import platform
import subprocess
from pathlib import Path

import numpy as np

from . import __version__


def run_stamp() -> dict[str, str]:
    """Library versions and git commit (``unknown`` outside a repository)."""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "unknown"
    return {
        "fireline": __version__,
        "python": platform.python_version(),
        "numpy": np.__version__,
        "git_commit": commit,
    }
