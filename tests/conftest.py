"""Shared fixtures.

Every test runs with outbound network connections blocked, so the offline-first
contract is checked by the suite itself.
"""

import socket

import numpy as np
import pytest

from fireline.physics.config import GRID
from fireline.physics.terrain import Terrain


def make_flat(**overrides: np.ndarray) -> Terrain:
    """Flat, uniform, dry grass with optional layer overrides."""
    layers = {
        "elevation": np.full((GRID, GRID), 1000.0),
        "fuel_density": np.full((GRID, GRID), 0.7),
        "fuel_moisture": np.full((GRID, GRID), 0.1),
        "land_cover": np.full((GRID, GRID), "grass"),
        "water": np.zeros((GRID, GRID), dtype=bool),
    }
    layers.update(overrides)
    return Terrain(**layers)


LOCAL = {"127.0.0.1", "::1", "localhost", "", None}


@pytest.fixture(autouse=True)
def block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Block outbound network access; loopback stays open for the API smoke test."""
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def local(address: object) -> bool:
        host = address[0] if isinstance(address, tuple) and address else address
        return host in LOCAL

    def connect(self: socket.socket, address: object) -> None:
        if not local(address):
            raise RuntimeError(f"network access is blocked in tests: {address!r}")
        real_connect(self, address)

    def connect_ex(self: socket.socket, address: object) -> int:
        if not local(address):
            raise RuntimeError(f"network access is blocked in tests: {address!r}")
        return real_connect_ex(self, address)

    def getaddrinfo(host: object, *args: object, **kwargs: object):
        if host not in LOCAL:
            raise RuntimeError(f"host lookup is blocked in tests: {host!r}")
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


@pytest.fixture
def flat() -> Terrain:
    """Uniform landscape."""
    return make_flat()
