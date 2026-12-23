"""SYNTHETIC blind sectors with known truth, since none is supplied for BLIND01/02.

Fires come from our own engine and readings from CAL01 class distributions, so these
sectors share the filter's physics and noise model. They are optimistic for it.
"""

from dataclasses import replace

import numpy as np

from ..io.series import series_from_packets
from ..physics.config import BLACKOUT_STEPS, SpreadConfig
from ..physics.engine import Simulation
from ..physics.terrain import Terrain
from .packets import Feed, supplied_feed

SECTORS = (("BLIND01", 0.55), ("BLIND01", 0.95), ("BLIND02", 0.55), ("BLIND02", 0.95))


def simulate_sector(
    terrain: Terrain, ignition: tuple[int, int], template: str, base_rate: float,
    seed: int, raw_values: np.ndarray, min_lag_steps: int,
) -> tuple[Feed, dict[int, dict[str, np.ndarray]]]:
    """A fire under ``template`` weather, its packets, and truth at every step."""
    source = supplied_feed(template, min_lag_steps)
    weather = series_from_packets(source.weather, template, BLACKOUT_STEPS + 6)
    sim = Simulation(terrain, [ignition], seed, weather,
                     replace(SpreadConfig(), base_rate=base_rate))
    states = [sim.state.copy()]
    for _ in range(BLACKOUT_STEPS + 6):
        sim.step()
        states.append(sim.state.copy())
    history = np.array(states)
    rng = np.random.default_rng([seed, 7002])
    rows = source.thermal
    kind = history[rows.event_step.to_numpy(), rows.row.to_numpy(), rows.col.to_numpy()]
    values = np.zeros(len(rows))
    for k in range(3):  # engine states 0, 1, 2 are the sensor classes
        values[kind == k] = rng.choice(raw_values[k].astype(float), int((kind == k).sum()))
    feed = Feed(rows.assign(value=values), source.weather, template, min_lag_steps)
    burnable = ~sim.barrier
    truth = {
        t: {"burnable": burnable,
            "new_affected_3": (history[t + 3] > 0) & (history[t] == 0),
            "new_affected_6": (history[t + 6] > 0) & (history[t] == 0)}
        for t in range(BLACKOUT_STEPS + 1)
    }
    return feed, truth
