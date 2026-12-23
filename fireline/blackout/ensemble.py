"""Many fires at once: the engine's spread rules, vectorised over ensemble members."""

import numpy as np

from ..physics.config import GRID, SpreadConfig
from ..physics.spotting import spot_probability
from ..physics.spread import (NEIGHBOURS, dead_moisture, downwind_unit, edge_probability,
                              fuel_factor, shift_grid)
from ..physics.terrain import Terrain
from ..physics.weather import Weather

NEVER = 10_000


class Ensemble:
    """Each member is a map of the step at which every cell catches fire."""

    def __init__(self, terrain: Terrain, ignition: tuple[int, int], members: int,
                 rng: np.random.Generator, config: SpreadConfig | None = None) -> None:
        self.terrain, self.config, self.rng = terrain, config or SpreadConfig(), rng
        self.barrier = terrain.barriers(self.config)
        self.duration = np.where(terrain.fuel_density >= self.config.heavy_fuel_density,
                                 self.config.heavy_burn_steps, self.config.burn_steps)
        self.arrival = np.full((members, GRID, GRID), NEVER, dtype=np.int16)
        self.arrival[(slice(None), *ignition)] = 0
        self.speed = np.exp(rng.uniform(np.log(0.4), np.log(1.6), members)).astype(np.float32)
        self._cache: dict[Weather, tuple[np.ndarray, np.ndarray]] = {}

    def _rates(self, weather: Weather) -> tuple[np.ndarray, np.ndarray]:
        """Ignition hazard per neighbour direction, and the spotting probability."""
        if weather not in self._cache:
            cfg, fuel = self.config, fuel_factor(self.terrain, weather, self.config)
            rates = []
            for d_row, d_col in NEIGHBOURS:
                p = edge_probability(self.terrain, weather, fuel, d_row, d_col, cfg)
                rate = -np.log1p(-np.minimum(p, 0.999999)) * ~self.barrier
                if d_row and d_col:
                    rate *= ~(shift_grid(self.barrier, d_row, 0, False)
                              & shift_grid(self.barrier, 0, d_col, False))
                rates.append(rate)
            spot = spot_probability(weather, dead_moisture(self.terrain, weather, cfg), cfg)
            self._cache[weather] = np.array(rates, dtype=np.float32), spot
        return self._cache[weather]

    def advance(self, arrival: np.ndarray, step: int, weather: Weather) -> None:
        """Move ``arrival`` in place from ``step`` to ``step + 1``."""
        rates, spot = self._rates(weather)
        burning = (arrival <= step) & (step < arrival.astype(np.int32) + self.duration)
        rows, cols = np.nonzero(burning.any(0))
        if rows.size == 0:
            return
        reach = self.config.spot_max_cells + 1
        box = (slice(max(rows.min() - reach, 0), rows.max() + reach + 1),
               slice(max(cols.min() - reach, 0), cols.max() + reach + 1))
        view, source = arrival[(slice(None), *box)], burning[(slice(None), *box)]
        hazard = np.zeros(view.shape, dtype=np.float32)
        height, width = view.shape[1:]
        for (d_row, d_col), rate in zip(NEIGHBOURS, rates):
            to = (slice(max(d_row, 0), height + min(d_row, 0)),
                  slice(max(d_col, 0), width + min(d_col, 0)))
            frm = (slice(max(-d_row, 0), height + min(-d_row, 0)),
                   slice(max(-d_col, 0), width + min(-d_col, 0)))
            hazard[(slice(None), *to)] += source[(slice(None), *frm)] * rate[box][to]
        hazard *= self.speed[:, None, None]
        draws = self.rng.standard_exponential(view.shape, dtype=np.float32)
        view[(view == NEVER) & (draws < hazard)] = step + 1
        self._spot(arrival, burning, spot, step, weather)

    def _spot(self, arrival: np.ndarray, burning: np.ndarray, probability: np.ndarray,
              step: int, weather: Weather) -> None:
        member, row, col = np.nonzero(burning)
        lit = self.rng.random(member.size) < probability[row, col]
        member, row, col = member[lit], row[lit], col[lit]
        north, east = downwind_unit(weather.wind_from_deg)
        jitter = np.radians(self.config.spot_jitter_deg)
        angle = np.arctan2(east, north) + self.rng.uniform(-jitter, jitter, member.size)
        reach = self.rng.integers(1, self.config.spot_max_cells + 1, member.size)
        row = row + np.rint(reach * np.cos(angle)).astype(int)
        col = col + np.rint(reach * np.sin(angle)).astype(int)
        ok = (row >= 0) & (row < GRID) & (col >= 0) & (col < GRID)
        member, row, col = member[ok], row[ok], col[ok]
        ok = ~self.barrier[row, col] & (arrival[member, row, col] == NEVER)
        arrival[member[ok], row[ok], col[ok]] = step + 1
