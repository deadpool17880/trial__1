"""Crew types and the state machine. Numbers come from resources.csv; types are assumed."""

from dataclasses import dataclass, field

import pandas as pd

from ..io.clean import RAW, cell_index

Cell = tuple[int, int]


@dataclass(frozen=True)
class CrewType:
    """ASSUMED per-type behaviour; the supplied data has no types."""

    name: str
    cells_per_step: int
    offroad_penalty: float
    cost_per_hour: float
    refill_steps: int


HAND = CrewType("hand", 1, 1.5, 1.0, 0)
DOZER = CrewType("dozer", 2, 2.0, 3.0, 1)
AERIAL = CrewType("aerial", 3, 1.0, 8.0, 1)
ASSIGNMENT = {"U1": AERIAL, "U2": HAND, "U3": DOZER, "U4": AERIAL, "U5": DOZER, "U6": HAND}


@dataclass
class Crew:
    """idle -> travelling -> cutting -> returning -> refilling -> rotating -> idle."""

    unit_id: str
    kind: CrewType
    base: Cell
    speed_m_per_min: float
    capacity: int
    cooldown_min: int
    position: Cell = (0, 0)
    state: str = "idle"
    load: int = 0
    wait: int = 0
    path: list[Cell] = field(default_factory=list)
    task: list[Cell] = field(default_factory=list)
    progress_m: float = 0.0
    busy_steps: int = 0
    distance_m: float = 0.0

    def __post_init__(self) -> None:
        self.position, self.load = self.base, self.capacity

    def assign(self, path: list[Cell], task: list[Cell]) -> None:
        """Start a job from idle."""
        if self.state != "idle":
            raise ValueError(f"{self.unit_id} is {self.state}, not idle")
        self.path, self.task, self.state = list(path), list(task), "travelling"

    def send_home(self, path: list[Cell]) -> None:
        """Abandon work and head to base."""
        self.path, self.task, self.state = list(path), [], "returning"

    def arrive_base(self) -> None:
        """Begin the refill and rest cycle."""
        self.state = "refilling" if self.kind.refill_steps else "rotating"
        rest = -(-self.cooldown_min // 10)
        self.wait = self.kind.refill_steps or rest

    def rest(self) -> None:
        """Count down refilling, then rotating, then become idle and full."""
        self.wait -= 1
        if self.wait > 0:
            return
        if self.state == "refilling":
            self.state = "rotating"
            self.wait = max(1, -(-self.cooldown_min // 10) - self.kind.refill_steps)
        else:
            self.state, self.load = "idle", self.capacity


def load_crews() -> list[Crew]:
    """The six supplied units."""
    rows = pd.read_csv(RAW / "core_reference" / "resources.csv")
    return [
        Crew(r.unit_id, ASSIGNMENT[r.unit_id], cell_index(r.start_cell),
             float(r.speed_m_per_min), int(r.capacity_cells), int(r.cooldown_min))
        for r in rows.itertuples()
    ]
