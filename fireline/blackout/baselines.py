"""Persistence and last-packet extrapolation."""

import numpy as np

from ..models.features import box_mean
from ..physics.spread import downwind_unit
from .packets import HOT, Feed

WINDOW = 12  # steps of hot readings treated as the current front
CAP = 15.0


def persistence() -> tuple[np.ndarray, np.ndarray]:
    """The fire does not move, so no cell is newly affected."""
    zero = np.zeros((64, 64))
    return zero, zero


def extrapolation_distance(feed: Feed, now: int) -> tuple[np.ndarray, np.ndarray]:
    """Wind-skewed distance to recently hot cells, and the cells already seen hot.

    A hot cell counts only with a second hot reading in its 3 x 3 window, which
    removes most isolated sensor noise.
    """
    seen = feed.seen(now)
    hot = seen[seen.value > HOT]
    distance = np.full((64, 64), CAP)
    ever = np.zeros((64, 64), bool)
    if hot.empty:
        return distance, ever
    count = np.zeros((64, 64))
    recent = hot[hot.event_step >= hot.event_step.max() - WINDOW]
    np.add.at(count, (recent.row.to_numpy(), recent.col.to_numpy()), 1)
    support = box_mean(count, 1) * 9 >= 1.5
    front = np.argwhere((count > 0) & support)
    ever = (count > 0) & support
    if front.size == 0:
        return distance, ever
    north, east = downwind_unit(feed.weather_at(now).wind_from_deg)
    rows, cols = np.mgrid[0:64, 0:64]
    d_row = rows[..., None] - front[:, 0]
    d_col = cols[..., None] - front[:, 1]
    skewed = np.hypot(d_row, d_col) - 0.5 * (d_row * north + d_col * east)
    return np.minimum(skewed.min(-1), CAP), ever
