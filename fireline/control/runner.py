"""Run one scenario under none, naive or ours, with identical crew mechanics."""

from dataclasses import dataclass

from collections.abc import Callable

import numpy as np

from ..io.layers import synthetic_roads
from ..models.net import load
from ..physics.config import BENCH_STEPS
from ..physics.engine import Simulation
from .crews import Cell, Crew, load_crews
from .planner import Decision, Planner
from .routing import route

WATER_STEPS = 6
STRATEGIES = ("none", "naive", "ours")


@dataclass
class Result:
    """Outcome of one run."""

    burned_ha: float
    contained_min: int | None
    crew_hours: float
    cost: float
    distance_km: float
    decisions: list[Decision]


def mask(cells: list[Cell]) -> np.ndarray:
    """Boolean grid with ``cells`` set."""
    grid = np.zeros((64, 64), dtype=bool)
    for cell in cells:
        grid[cell] = True
    return grid


def naive_task(sim: Simulation, crew: Crew, claimed: np.ndarray) -> list[Cell]:
    """Unburned cells touching the flame nearest to this crew."""
    flames = np.argwhere(sim.state == 1)
    for flame in flames[np.argsort(np.hypot(*(flames - crew.position).T))]:
        cells = [
            (int(flame[0]) + r, int(flame[1]) + c)
            for r in (-1, 0, 1) for c in (-1, 0, 1)
            if 0 <= flame[0] + r < 64 and 0 <= flame[1] + c < 64
        ]
        cells = [c for c in cells if sim.state[c] == 0 and not (sim.barrier | sim.line | claimed)[c]]
        if cells:
            return cells[: crew.load]
    return []


def advance(sim: Simulation, crew: Crew, roads: np.ndarray) -> None:
    """Move, work or rest one crew for ten minutes."""
    if crew.state in ("refilling", "rotating"):
        crew.rest()
        return
    if crew.state == "idle":
        return
    crew.busy_steps += 1
    if crew.state in ("travelling", "returning"):
        crew.progress_m += crew.speed_m_per_min * 10
        while crew.path:
            nxt = crew.path[0]
            length = 100 * np.hypot(nxt[0] - crew.position[0], nxt[1] - crew.position[1])
            need = length * (1.0 if roads[nxt] else crew.kind.offroad_penalty)
            if crew.progress_m < need:
                return
            crew.progress_m -= need
            crew.distance_m += length
            crew.position = crew.path.pop(0)
        crew.progress_m = 0.0
        if crew.state == "returning":
            crew.arrive_base()
        else:
            crew.state = "cutting"
        return
    for _ in range(crew.kind.cells_per_step):
        if not crew.task or crew.load <= 0:
            break
        cell = crew.task.pop(0)
        crew.position = cell
        if crew.kind.name == "aerial":
            sim.drop_water(mask([cell]), WATER_STEPS)
        else:
            sim.build_line(mask([cell]))
        # Fatigue: steep ground uses twice the capacity.
        crew.load -= 2 if sim.terrain.slope_deg()[cell] > 20 else 1


def run(
    sim: Simulation, strategy: str, steps: int = BENCH_STEPS, budget_hours: float = 36.0,
    on_step: Callable[[Simulation], None] | None = None,
) -> Result:
    """Simulate ``steps`` steps. Contained means no burning cell remains."""
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy}")
    roads = synthetic_roads()
    crews = [] if strategy == "none" else load_crews()
    planner = Planner(load(), roads) if strategy == "ours" else None
    decisions: list[Decision] = []
    contained = None
    for step in range(steps):
        if contained is None and not (sim.state == 1).any():
            contained = step * 10
        blocked = (sim.state == 1) | sim.terrain.water
        claimed = mask([c for crew in crews for c in crew.task])
        ready = False
        if sum(c.busy_steps for c in crews) / 6 >= budget_hours:
            sim.step()
            if on_step:
                on_step(sim)
            continue
        for crew in crews:
            if crew.state == "idle" and contained is None:
                if planner:
                    if not ready:
                        planner.prepare(sim)
                        ready = True
                    found = planner.choose(sim, crew, claimed)
                    task, info = found if found else ([], {})
                else:
                    task, info = naive_task(sim, crew, claimed), {}
                path = route(crew.position, task[0], roads, blocked,
                             crew.kind.offroad_penalty) if task else None
                if path is not None:
                    crew.assign(path, task)
                    claimed |= mask(task)
                    if info:
                        row, col = task[0]
                        text = (
                            f"{crew.unit_id} ({crew.kind.name}) -> cell ({row}, {col}), risk "
                            f"{info['risk']:.2f}, slope {info['slope']:.0f} deg, anchor: "
                            f"{info['anchor']}, {info['wui']} WUI cells within 400 m"
                        )
                        decisions.append(Decision(
                            step, crew.unit_id, crew.kind.name, (row, col), len(task),
                            info["risk"], info["slope"], info["anchor"], info["wui"], text))
            elif crew.state == "cutting" and (not crew.task or crew.load <= 0):
                if crew.load <= 2 or contained is not None:
                    crew.send_home(route(crew.position, crew.base, roads, blocked,
                                         crew.kind.offroad_penalty) or [])
                else:
                    crew.task, crew.state = [], "idle"
            advance(sim, crew, roads)
        sim.step()
        if on_step:
            on_step(sim)
    return Result(
        burned_ha=sim.affected_ha(),
        contained_min=contained,
        crew_hours=sum(c.busy_steps for c in crews) / 6,
        cost=sum(c.busy_steps * c.kind.cost_per_hour for c in crews) / 6,
        distance_km=sum(c.distance_m for c in crews) / 1000,
        decisions=decisions,
    )
