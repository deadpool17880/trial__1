"""Particle filter: simulate many fires, keep those that agree with arrived packets."""

import numpy as np

from ..physics.terrain import Terrain
from .ensemble import NEVER, Ensemble
from .packets import BINS, Feed

MEMBERS = 384  # chosen with TEMPER on CAL01 steps 18-42
TEMPER = 0.1


class ParticleFilter:
    """Sequential importance resampling with tempered likelihoods.

    ``temper`` below 1 stops thousands of noisy readings collapsing the ensemble.
    ``temper=0`` ignores the sensors (the ablation).
    """

    def __init__(self, terrain: Terrain, ignition: tuple[int, int], feed: Feed,
                 likelihood: np.ndarray, temper: float, seed: int,
                 members: int = MEMBERS) -> None:
        self.rng = np.random.default_rng([seed, 7001])
        self.fires = Ensemble(terrain, ignition, members, self.rng)
        self.feed, self.temper = feed, temper
        self.log_like = np.log(likelihood)
        self.log_weight = np.zeros(members)
        self.now = 0

    def weights(self) -> np.ndarray:
        """Normalised member weights."""
        w = np.exp(self.log_weight - self.log_weight.max())
        return w / w.sum()

    def _assimilate(self) -> None:
        rows = self.feed.arrived(self.now)
        if rows.empty or self.temper == 0:
            return
        r, c = rows.row.to_numpy(), rows.col.to_numpy()
        event = rows.event_step.to_numpy()
        arrival = self.fires.arrival[:, r, c].astype(np.int32)
        burning = (arrival <= event) & (event < arrival + self.fires.duration[r, c])
        kind = np.where(arrival > event, 0, np.where(burning, 1, 2))
        bins = np.minimum(np.searchsorted(BINS, rows.value.to_numpy(), "right") - 1, 9)
        like = self.log_like[kind, bins] - self.log_like[0, bins]
        self.log_weight += self.temper * (like * rows.quality_hint.to_numpy()).sum(1)

    def _resample(self) -> None:
        w = self.weights()
        n = len(w)
        if 1.0 / np.square(w).sum() >= n / 2:
            return
        picks = np.searchsorted(np.cumsum(w), (self.rng.random() + np.arange(n)) / n)
        picks = np.minimum(picks, n - 1)
        fires = self.fires
        fires.arrival = fires.arrival[picks]
        noise = np.exp(self.rng.normal(0, 0.08, n)).astype(np.float32)
        fires.speed = np.clip(fires.speed[picks] * noise, 0.3, 2.0).astype(np.float32)
        self.log_weight = np.zeros(n)

    def update(self) -> None:
        """Advance one step using only what has arrived by the new time."""
        weather = self.feed.weather_at(self.now + 1)
        self.fires.advance(self.fires.arrival, self.now, weather)
        self.now += 1
        self._assimilate()
        self._resample()

    def forecast(self) -> tuple[np.ndarray, np.ndarray]:
        """P(cell newly affected within 30 min) and within 60 min."""
        weather = self.feed.weather_at(self.now)
        branch = self.fires.arrival.copy()
        for step in range(self.now, self.now + 6):
            self.fires.advance(branch, step, weather)
        w = self.weights()
        new = (branch > self.now) & (branch < NEVER)
        p30, p60 = (np.tensordot(w, new & (branch <= self.now + h), 1) for h in (3, 6))
        return p30, p60
