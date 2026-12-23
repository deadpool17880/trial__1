"""Grid-level inference."""

import numpy as np

from ..physics.config import SpreadConfig
from ..physics.terrain import Terrain
from ..physics.weather import Weather
from .features import features
from .net import predict


def new_spread(
    params: list[np.ndarray],
    terrain: Terrain,
    state: np.ndarray,
    weather: Weather,
    config: SpreadConfig,
) -> tuple[np.ndarray, np.ndarray]:
    """P(unaffected cell becomes affected) within 30 and 60 minutes."""
    x = features(terrain, state == 1, weather, config)
    open_cell = (state == 0) & ~terrain.barriers(config) & (x[..., 0] < 1.0)
    p30, p60 = np.zeros(state.shape), np.zeros(state.shape)
    p30[open_cell], p60[open_cell] = predict(params, x[open_cell])
    return p30, p60
