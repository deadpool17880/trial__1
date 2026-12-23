"""Discrete-time fire simulation with deterministic, strategy-independent randomness."""

import numpy as np

from .config import GRID, SpreadConfig
from .spotting import SpotFire, spot_probability, throw_embers
from .spread import NEIGHBOURS, dead_moisture, edge_probability, fuel_factor, shift_grid
from .terrain import BoolGrid, Terrain
from .weather import ShiftSchedule

UNBURNED, BURNING, BURNED = 0, 1, 2


class Simulation:
    """Fire state on one landscape.

    Random draws depend only on (seed, step), so strategies compared under the
    same seed face identical luck (common random numbers).
    """

    def __init__(
        self,
        terrain: Terrain,
        ignitions: list[tuple[int, int]],
        seed: int,
        schedule: ShiftSchedule | None = None,
        config: SpreadConfig | None = None,
    ) -> None:
        self.terrain = terrain
        self.seed = seed
        self.schedule = schedule or ShiftSchedule()
        self.config = config or SpreadConfig()
        self.step_index = 0
        self.barrier = terrain.barriers(self.config)
        self.line = np.zeros((GRID, GRID), dtype=bool)
        self.wet = np.zeros((GRID, GRID), dtype=np.int16)
        self.state = np.full((GRID, GRID), UNBURNED, dtype=np.int8)
        self.age = np.zeros((GRID, GRID), dtype=np.int16)
        self.spot_log: list[SpotFire] = []
        for cell in ignitions:
            if self.barrier[cell]:
                raise ValueError(f"ignition {cell} is on a non-burnable cell")
            self.state[cell] = BURNING

    def build_line(self, cells: BoolGrid) -> int:
        """Add control line on unburned burnable cells; return how many were added."""
        new = cells & (self.state == UNBURNED) & ~self.barrier & ~self.line
        self.line |= new
        return int(new.sum())

    def drop_water(self, cells: BoolGrid, steps: int) -> int:
        """Block spread into unburned cells for ``steps`` steps."""
        new = cells & (self.state == UNBURNED) & ~self.barrier & ~self.line
        self.wet[new] = steps
        return int(new.sum())

    def counts(self) -> dict[str, int]:
        """Cell counts per state. They always sum to the grid size."""
        return {
            "unburned": int((self.state == UNBURNED).sum()),
            "burning": int((self.state == BURNING).sum()),
            "burned": int((self.state == BURNED).sum()),
        }

    def affected_ha(self) -> float:
        """Burning plus burned area; one cell is one hectare."""
        return float((self.state != UNBURNED).sum())

    def contained(self) -> bool:
        """True when the fire cannot reach unburned ground.

        Standard meaning: a closed line of control line, water or non-burnable
        barrier separates every burning cell from the open edge of the map. The
        fire may still burn inside that perimeter.
        """
        solid = self.barrier | self.line | (self.wet > 0)
        open_cells = ~solid
        seen = np.zeros_like(open_cells)
        seen[0, :] |= open_cells[0, :]
        seen[-1, :] |= open_cells[-1, :]
        seen[:, 0] |= open_cells[:, 0]
        seen[:, -1] |= open_cells[:, -1]
        if (seen & (self.state == BURNING)).any():
            return False
        while True:
            grown = seen.copy()
            for d_row, d_col in NEIGHBOURS:
                grown |= shift_grid(seen, d_row, d_col, fill=False)
            grown &= open_cells
            if (grown & (self.state == BURNING)).any():
                return False
            if grown.sum() == seen.sum():
                return True
            seen = grown

    def step(self) -> None:
        """Advance ten minutes."""
        cfg = self.config
        weather = self.schedule.at(self.step_index)
        rng = np.random.default_rng([self.seed, self.step_index])
        spread_draws = rng.random((len(NEIGHBOURS), GRID, GRID))
        spot_draws = rng.random((3, GRID, GRID))

        burning = self.state == BURNING
        solid = self.barrier | self.line | (self.wet > 0)
        receptive = (self.state == UNBURNED) & ~solid
        fuel = fuel_factor(self.terrain, weather, cfg)
        ignite = np.zeros((GRID, GRID), dtype=bool)

        for i, (d_row, d_col) in enumerate(NEIGHBOURS):
            source = shift_grid(burning, d_row, d_col, fill=False)
            if d_row and d_col:
                # Block diagonal leaks between two solid corner cells.
                corner_a = shift_grid(solid, d_row, 0, fill=False)
                corner_b = shift_grid(solid, 0, d_col, fill=False)
                source &= ~(corner_a & corner_b)
            probability = edge_probability(self.terrain, weather, fuel, d_row, d_col, cfg)
            ignite |= source & (spread_draws[i] < probability)
        ignite &= receptive

        spots = throw_embers(
            self.step_index + 1,
            burning,
            receptive & ~ignite & (fuel > 0),
            spot_probability(weather, dead_moisture(self.terrain, weather, cfg), cfg),
            weather,
            spot_draws,
            cfg,
        )
        self.spot_log.extend(spots)
        for spot in spots:
            ignite[spot.target] = True

        self.age[burning] += 1
        duration = np.where(
            self.terrain.fuel_density >= cfg.heavy_fuel_density,
            cfg.heavy_burn_steps,
            cfg.burn_steps,
        )
        self.state[burning & (self.age >= duration)] = BURNED
        self.state[ignite] = BURNING
        self.wet[self.wet > 0] -= 1
        self.step_index += 1
