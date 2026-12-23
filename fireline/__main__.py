"""``python -m fireline --seed 42`` runs one uncontrolled fire."""

import argparse
import json

from .meta import run_stamp
from .physics.config import BENCH_STEPS
from .io.clean import cell_index, load_terrain
from .physics.engine import Simulation


def main() -> None:
    """Run the simulation and print a JSON summary."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--steps", type=int, default=BENCH_STEPS)
    args = parser.parse_args()
    sim = Simulation(load_terrain({}), [cell_index("C2015")], args.seed)
    for _ in range(args.steps):
        sim.step()
    summary = {
        "data": "supplied_core_terrain",
        "seed": args.seed,
        "steps": args.steps,
        "affected_ha": sim.affected_ha(),
        "counts": sim.counts(),
        "spot_fires": len(sim.spot_log),
        "stamp": run_stamp(),
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
