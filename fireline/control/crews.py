"""Crew types, the state machine and the resource sheet loader.

The supplied ``resources.csv`` gives unit ids, bases, road and off-road speeds,
capacities, cooldowns and refill times. Crew types (hand, dozer, aerial) and their
cost or production rates are our assumptions: the supplied data has no types.
"""

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ..io.clean import RAW, cell_index
from ..physics.config import GRID

Cell = tuple[int, int]


@dataclass(frozen=True)
class CrewType:
    """ASSUMED per-type behaviour; the supplied data has no types."""

    name: str
    cells_per_step: int
    cost_per_hour: float
    refill_steps: int


HAND = CrewType("hand", 1, 1.0, 0)
DOZER = CrewType("dozer", 2, 3.0, 1)
AERIAL = CrewType("aerial", 3, 8.0, 1)
TYPES = {t.name: t for t in (HAND, DOZER, AERIAL)}
ASSIGNMENT = {"U1": AERIAL, "U2": HAND, "U3": DOZER, "U4": AERIAL, "U5": DOZER, "U6": HAND}
REQUIRED = (
    "unit_id", "crew_type", "start_cell", "hub_cell", "road_speed_m_per_min",
    "offroad_speed_m_per_min", "capacity_cells", "cooldown_min", "refill_min",
)
LIMITS = {
    "road_speed_m_per_min": (1.0, 150.0),
    "offroad_speed_m_per_min": (1.0, 150.0),
    "capacity_cells": (1, 50),
    "cooldown_min": (0, 240),
    "refill_min": (0, 120),
}


@dataclass
class Crew:
    """idle -> travelling -> cutting -> returning -> refilling -> rotating -> idle."""

    unit_id: str
    kind: CrewType
    base: Cell
    road_speed_m_per_min: float
    offroad_speed_m_per_min: float
    capacity: int
    cooldown_min: int
    hub: Cell = (0, 0)
    refill_min: int = 0
    position: Cell = (0, 0)
    state: str = "idle"
    load: int = 0
    wait: int = 0
    path: list[Cell] = field(default_factory=list)
    task: list[Cell] = field(default_factory=list)
    progress_m: float = 0.0
    busy_steps: int = 0
    distance_m: float = 0.0
    refills: int = 0
    rotations: int = 0
    line_cells: int = 0
    water_cells: int = 0

    def __post_init__(self) -> None:
        self.position, self.load = self.base, self.capacity

    def assign(self, path: list[Cell], task: list[Cell]) -> None:
        """Start a job from idle."""
        if self.state != "idle":
            raise ValueError(f"{self.unit_id} is {self.state}, not idle")
        self.path, self.task, self.state = list(path), list(task), "travelling"

    def send_home(self, path: list[Cell]) -> None:
        """Abandon work and head to base or to the crew hub."""
        self.path, self.task, self.state = list(path), [], "returning"

    def stage(self) -> None:
        """Refill on the fireline (ASSUMED water tender) and go back to work here."""
        self.task = []
        self.state = "refilling" if self.refill_steps else "rotating"
        self.wait = self.refill_steps or -(-self.cooldown_min // 10)

    @property
    def refill_steps(self) -> int:
        """Refill wait in ten-minute steps, rounded up."""
        return -(-self.refill_min // 10)

    def arrive_base(self) -> None:
        """Begin the refill or rest cycle."""
        rest = -(-self.cooldown_min // 10)
        self.state = "refilling" if self.refill_min > 0 else "rotating"
        self.wait = max(1, self.refill_steps) if self.refill_min > 0 else rest

    def rest(self) -> None:
        """Count down refilling, then rotating, then become idle and full."""
        self.wait -= 1
        if self.wait > 0:
            return
        if self.state == "refilling":
            self.refills += 1
            self.state = "rotating"
            self.wait = max(1, -(-self.cooldown_min // 10) - self.refill_steps)
        else:
            self.rotations += 1
            self.state, self.load = "idle", self.capacity


def validate_resources(frame: pd.DataFrame) -> None:
    """Raise ValueError when the resource sheet is malformed or out of range."""
    missing = [c for c in REQUIRED if c not in frame.columns]
    if missing:
        raise ValueError(f"resources.csv is missing columns: {', '.join(missing)}")
    if frame.unit_id.duplicated().any():
        raise ValueError("resources.csv has duplicate unit_id values")
    for row in frame.itertuples():
        if row.crew_type not in TYPES:
            raise ValueError(f"{row.unit_id}: unknown crew_type {row.crew_type!r}")
        for name in ("start_cell", "hub_cell"):
            cell = cell_index(getattr(row, name))
            if not (0 <= cell[0] < GRID and 0 <= cell[1] < GRID):
                raise ValueError(f"{row.unit_id}: {name} {getattr(row, name)} is off the grid")
        for name, (low, high) in LIMITS.items():
            value = getattr(row, name)
            if not low <= value <= high:
                raise ValueError(f"{row.unit_id}: {name}={value} outside {low}..{high}")


def resource_frame(path: Path | None = None) -> pd.DataFrame:
    """Read and validate the resource sheet."""
    frame = pd.read_csv(path or RAW / "core_reference" / "resources.csv")
    validate_resources(frame)
    return frame


def load_crews(path: Path | None = None) -> list[Crew]:
    """The six supplied units, with speeds, hub and refill time from the sheet."""
    rows = resource_frame(path)
    out = []
    for r in rows.itertuples():
        kind = TYPES.get(r.crew_type, ASSIGNMENT.get(r.unit_id))
        if kind is None:
            raise ValueError(f"{r.unit_id}: no crew type")
        out.append(Crew(
            r.unit_id, kind, cell_index(r.start_cell),
            float(r.road_speed_m_per_min), float(r.offroad_speed_m_per_min),
            int(r.capacity_cells), int(r.cooldown_min),
            hub=cell_index(r.hub_cell), refill_min=int(r.refill_min),
        ))
    return out
