# Implementation roadmap

Status per phase. "Done" means the code is in the repository and a check backs it.

| phase | state | evidence |
| --- | --- | --- |
| 0. Audit | Done | `docs/ENGINEERING_AUDIT.md` |
| 1. Physics | Done | `physics/` plus `tests/test_spread.py`, `test_engine.py`, `test_physics_invariants.py` |
| 2. Prediction | Done | `models/`, `data/model_report.json`, held-out regimes with bootstrap CIs |
| 3. Containment | Done, with an honest negative result | `control/feasibility.py`, `containment.py`, `RESULTS.md` |
| 4. Multi-agent | Done | `control/crews.py`, `routing.py`, `planner.py`, decision log |
| 5. BLACKOUT | Done | `blackout/`, `data/blackout_report.json`, leakage tests |
| 6. Resource use | Done | `Result` fields, `ha_saved_per_100m_firebreak`, benchmark table |
| 7. Benchmarking | Done | 30 seeds, two cases, paired tests, `data/benchmark.json` |
| 8. Dashboard | Done | `ui/index.html`, `/api/*` routes |
| 9. Reliability | Done | schema guards, determinism tests, offline CLI and server |
| 10. Documentation | Done | this folder plus `README.md`, `RESULTS.md` |

## Work done in this change

1. Feasibility estimate (`control/feasibility.py`). One work cycle per crew
   includes travel twice per load, refill and rest. It compares the ring
   perimeter with the fire arrival time.
2. Planner integration. The verdict is written into every closing decision and
   into `Result.feasibility`. A closable ring is adopted once, after three steps,
   when the measured spread supports it.
3. Containment boundary sweep (`fireline/containment.py`, `make boundary`).
   Sweeps the spread constant only, and reports where a line holds.
4. Report and evaluation. `RESULTS.md` gains a "Containment boundary" section;
   `eval_summary.json` gains the feasibility verdict and the first rate that holds.

## Design decisions and why

- Equal ring arcs, not work-rate weighted arcs. A weighted split gave 828 ha in
  the standard case but cut WUI cells saved from 1.8 to 0.7 and made the stress
  case worse. Reverted.
- Ring adoption is limited to one commit. Letting the planner re-adopt a ring at
  every step made the crews rebuild arcs and cost the stress case its margin.
- The feasibility estimate is an upper bound. It is used to state infeasibility,
  not to promise success.

## Open work, in order of expected effect

1. Faster line production would need a change to the supplied resources (more
   units, or aerial retardant that does not expire after six steps). Both are
   outside the hackathon constraints.
2. Real terrain, fuel and weather rasters. The supplied data is a 64 x 64 CSV
   grid with no projection.
3. BLIND01/02 cannot be scored without truth.
4. A browser pass over the dashboard, which was not repeated here.
