"""Run one scenario under none, naive or ours, with identical crew mechanics."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from ..io.layers import synthetic_priority, synthetic_roads
from ..models.net import load
from ..physics.config import BENCH_STEPS
from ..physics.engine import Simulation
from .crews import Cell, Crew, load_crews
from .dispatch import NEAR_STATIC_SPREAD, arc_span_for
from .planner import Decision, Planner
from .routing import route

WATER_STEPS = 6
STRATEGIES = ("none", "naive", "ours")


@dataclass
class Result:
    """Outcome of one run, with travel, line and refill accounting."""

    burned_ha: float
    contained_min: int | None
    ring_held: float
    crew_hours: float
    cost: float
    distance_km: float
    decisions: list[Decision]
    travel_m: float = 0.0
    line_m: float = 0.0
    water_m: float = 0.0
    refills: int = 0
    rotations: int = 0
    units_used: int = 0
    priority_cells: int = 0
    priority_burned: int = 0
    feasibility: dict | None = None


def mask(cells: list[Cell]) -> np.ndarray:
    """Boolean grid with ``cells`` set."""
    grid = np.zeros((64, 64), dtype=bool)
    for cell in cells:
        grid[cell] = True
    return grid


def ghat_factor(sim: Simulation, here: Cell, nxt: Cell) -> float:
    """Extra travel cost for a steep ghat step: up to 1.5x off road, never downhill bonus."""
    rise = float(sim.terrain.elevation[nxt] - sim.terrain.elevation[here])
    return 1.0 + 0.5 * min(1.0, max(0.0, rise) / 100.0)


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
    """Move, work or rest one crew for ten minutes.

    Travel is priced per step: road speed on a road cell, off-road speed elsewhere,
    plus up to 1.5x on a steep uphill ghat step.
    """
    if crew.state in ("refilling", "rotating"):
        crew.rest()
        return
    if crew.state == "idle":
        return
    crew.busy_steps += 1
    if crew.state in ("travelling", "returning"):
        crew.progress_m += crew.road_speed_m_per_min * 10
        while crew.path:
            nxt = crew.path[0]
            length = 100 * np.hypot(nxt[0] - crew.position[0], nxt[1] - crew.position[1])
            slowdown = 1.0 if roads[nxt] else crew.road_speed_m_per_min / crew.offroad_speed_m_per_min
            need = length * slowdown * ghat_factor(sim, crew.position, nxt)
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
    # Drop cells the fire reached first, so no step is spent on lost ground.
    crew.task = [c for c in crew.task if sim.state[c] == 0 and not sim.line[c]]
    for _ in range(crew.kind.cells_per_step):
        if not crew.task or crew.load <= 0:
            break
        cell = crew.task.pop(0)
        crew.position = cell
        if crew.kind.name == "aerial":
            # Water is a load that runs out and is resupplied.
            crew.water_cells += sim.drop_water(mask([cell]), WATER_STEPS)
            crew.load -= 1
        else:
            cut = sim.build_line(mask([cell]))
            crew.line_cells += cut
            # A tank of fuel or water is a finite load for every crew type too.
            crew.load -= 1


def run(
    sim: Simulation, strategy: str, steps: int = BENCH_STEPS, budget_hours: float = 36.0,
    on_step: Callable[[Simulation], None] | None = None,
    priority_mask: np.ndarray | None = None,
    use_feasibility: bool = True,
    planner_mode: str = "ring",
    crews: list[Crew] | None = None,
) -> Result:
    """Simulate ``steps`` steps. Contained means a closed line holds the fire in."""
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy}")
    if planner_mode not in ("auto", "ring"):
        raise ValueError(f"unknown planner mode {planner_mode}")
    roads = synthetic_roads()
    # Homes 1.0, tea estates 0.6, ridges 0.4. Same map for every strategy.
    priority = (synthetic_priority(sim.terrain.elevation) if priority_mask is None
                else priority_mask)
    # ``crews`` lets a caller stage the same units closer to the fire. The
    # benchmark does not do this: it reads the supplied bases from the sheet.
    crews = [] if strategy == "none" else (load_crews() if crews is None else crews)
    planner = Planner(load(), roads, priority) if strategy == "ours" else None
    decisions: list[Decision] = []
    contained = None
    radius = None
    arc_key: object = "unset"
    for step in range(steps):
        if contained is None:
            if not (sim.state == 1).any() or sim.contained():
                contained = step * 10
        elif (sim.state == 1).any() and not sim.contained():
            contained = None  # the line was breached after we declared it held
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
                phase = "attack"
                if planner:
                    if not ready:
                        planner.prepare(sim)
                        ready = True
                    if radius is None:
                        radius = (planner.plan_ring(sim, crews, steps) if use_feasibility
                                  else planner.suggest_radius(sim, crews))
                    # Regime-aware dispatch: set arc span from the chosen regime.
                    planner.arc_span_deg = arc_span_for(planner.regime)
                    if planner.arc_key != arc_key:
                        planner.assign_arcs(sim, radius, crews)
                        arc_key = planner.arc_key
                    # Ordered list of phases to try, chosen by regime.
                    near_static = float(getattr(sim.config, "base_rate", 1.0)) <= NEAR_STATIC_SPREAD
                    if planner_mode == "ring" and not near_static:
                        effective_regime = "containment"
                    else:
                        effective_regime = planner.regime
                    if effective_regime == "containment":
                        order = [("close", "close"), ("choose", "attack")]
                    elif planner.regime == "intercept":
                        order = [("intercept", "intercept"), ("close", "close"), ("choose", "attack")]
                    elif planner.regime == "wui_triage":
                        order = [("choose", "attack"), ("close", "close"), ("intercept", "intercept")]
                    elif near_static:
                        # Near-static fires: direct attack next to the flame first.
                        order = [("direct", "attack"), ("choose", "attack"), ("close", "close")]
                    else:  # flank
                        order = [("close", "close"), ("intercept", "intercept"), ("choose", "attack")]
                    found, phase = None, "close"
                    for method, ph in order:
                        if found is not None:
                            break
                        fn = getattr(planner, method, None)
                        if fn is None:
                            continue
                        if method == "close":
                            found, phase = fn(sim, crew, claimed, radius), ph
                        elif method == "intercept":
                            found, phase = fn(sim, crew, claimed), ph
                        else:
                            found, phase = fn(sim, crew, claimed), ph
                    task, info = found if found else ([], {})
                else:
                    task, info = naive_task(sim, crew, claimed), {}
                # Deconfliction: never send two crews to the same cell.
                task = [c for c in task if not claimed[c]]
                path = route(crew.position, task[0], roads, blocked,
                             crew.road_speed_m_per_min / crew.offroad_speed_m_per_min,
                             sim.terrain.elevation) if task else None
                if path is not None:
                    crew.assign(path, task)
                    claimed |= mask(task)
                    if info:
                        row, col = task[0]
                        verb = {"close": "close line", "intercept": "intercept fire"}.get(
                            phase, "anchor line")
                        text = (
                            f"{crew.unit_id} ({crew.kind.name}) {verb} -> cell ({row}, {col}), "
                            f"risk {info['risk']:.2f}, slope {info['slope']:.0f} deg, anchor: "
                            f"{info['anchor']}, {info['wui']} WUI cells within 400 m"
                        )
                        if "arrival_steps" in info:
                            text += (f" | fire in {info['arrival_steps']:.0f} steps, "
                                     f"work {info['work_steps']:.0f} steps")
                        if phase == "close" and planner.feasible is not None:
                            text += f" | {planner.feasible.reason}"
                        decisions.append(Decision(
                            step, crew.unit_id, crew.kind.name, phase, (row, col), len(task),
                            info["risk"], info["slope"], info["anchor"], info["wui"], text))
            elif crew.state == "cutting" and (not crew.task or crew.load <= 0):
                if contained is not None:
                    crew.send_home(route(crew.position, crew.base, roads, blocked,
                                         crew.road_speed_m_per_min / crew.offroad_speed_m_per_min,
                                         sim.terrain.elevation) or [])
                elif crew.refill_min > 0:
                    # Hub loop: fly or drive to the road hub, refill, then re-task.
                    crew.send_home(route(crew.position, crew.hub, roads, blocked,
                                         crew.road_speed_m_per_min / crew.offroad_speed_m_per_min,
                                         sim.terrain.elevation) or [])
                elif crew.load <= 0:
                    crew.stage()
                else:
                    crew.task, crew.state = [], "idle"  # next order, same line
            advance(sim, crew, roads)
        sim.step()
        if on_step:
            on_step(sim)
    held = -1.0
    if planner is not None and radius is not None and planner.origin is not None:
        ring = planner.ring(sim, radius)
        blocked_ring = ring & (sim.line | sim.barrier | (sim.wet > 0))
        held = float(blocked_ring.sum() / max(1, int(ring.sum())))
    return Result(
        burned_ha=sim.affected_ha(),
        contained_min=contained,
        ring_held=held,
        crew_hours=sum(c.busy_steps for c in crews) / 6,
        cost=sum(c.busy_steps * c.kind.cost_per_hour for c in crews) / 6,
        distance_km=sum(c.distance_m for c in crews) / 1000,
        decisions=decisions,
        travel_m=float(sum(c.distance_m for c in crews)),
        line_m=100.0 * sum(c.line_cells for c in crews),
        water_m=100.0 * sum(c.water_cells for c in crews),
        refills=sum(c.refills for c in crews),
        rotations=sum(c.rotations for c in crews),
        units_used=sum(1 for c in crews if c.busy_steps),
        priority_cells=int((priority > 0).sum()),
        priority_burned=int(((priority > 0) & (sim.state != 0)).sum()),
        feasibility=(planner.feasible.as_dict()
                    if planner is not None and planner.feasible is not None else None),
    )
