# Architecture

Offline Python package, no service dependencies. One grid: 64 x 64 cells, 100 m
cells, 10-minute steps. Benchmark runs cover 36 steps (6 hours); BLACKOUT runs
cover 72 steps (12 hours), which matches the supplied checkpoints.

## Modules

| package | role |
| --- | --- |
| `fireline/io` | Read, validate and clean the supplied CSVs. `schemas.py` holds the contract, `clean.py` the repairs and the finiteness guard, `bulid.py` the provenance audit, `layers.py` the synthetic roads and homes, `calibrate.py` the CAL01 fit and held-out steps. |
| `fireline/physics` | `config.py` constants, `terrain.py` layers and barriers, `weather.py` shift schedule, `spread.py` probability factors, `spotting.py` embers, `engine.py` the cellular automaton. |
| `fireline/models` | `features.py` per-cell features, `net.py` the two-head MLP, `train.py` training and held-out scoring, `forecast.py` grid inference, `regimes.py` scenario generators, `metrics.py` scores and bootstrap intervals. |
| `fireline/control` | `crews.py` units and state machine, `routing.py` A*, `planner.py` dispatch, `closing.py` front geometry, `feasibility.py` ring verdict, `arrival.py` predicted arrival time, `mincut.py` optimal firebreak placement, `runner.py` the episode loop. |
| `fireline/blackout` | `packets.py` delayed feeds, `ensemble.py` vectorised fires, `filter.py` particle filter, `predict.py` calibration, `baselines.py` reference models, `score.py` metrics, `simworld.py` synthetic sectors, `run.py` the report, `band.py` seed range, `dispatch.py` target picks. |
| `fireline/api` | `server.py` routes, `data.py` payloads. |
| `fireline/ui` | One HTML page, no build step. |
| `fireline/bench.py`, `containment.py`, `ignition.py`, `report.py` | Benchmark, containment boundary sweep, ignition risk, RESULTS writer. |
| `fireline/artifacts/eval_summary.py` | Before/after table and blockers. |

## Data flow

1. `make data` reads `data/raw/*.csv`, validates, audits, writes `data/provenance.json`.
2. `make train` builds synthetic supervised rows from the engine, trains the MLP,
   writes `fireline/models/weights.npz` and `data/model_report.json`.
3. `make bench` runs none, naive and ours on 30 seeds, writes `data/benchmark.json`.
4. `make boundary` sweeps the spread rate, writes `data/containment_boundary.json`.
5. `make blackout` runs the filter over CAL01, the synthetic sectors and
   BLIND01/02, writes `data/blackout_report.json` and `data/blind_predictions.csv`.
6. `make risk` fits the ignition model on the supplied transitions and writes
   `data/ignition_risk.json`; `/api/ignition` serves it.
7. `make results` writes `RESULTS.md` from those JSON files only, so prose cannot
   drift from the numbers. `make blackout LAG=30` and `LAG=40` write
   `data/blackout_report_lag30.json` and `data/blackout_report_lag40.json`, which
   RESULTS.md reads next to the lag-20 report.

Benchmark cases (`fireline/bench.py`): `standard`, `stress` (dry canyon, 11 m/s
wind) and `wind_shift_180` (standard terrain with a 180-degree wind reversal at
step 12). All three share the same seeds, budget and crew sheet.
7. `make eval` re-runs the benchmark and the tests, then writes
   `artifacts/eval_summary.json`.
8. `make run` serves the page; every payload is read from `data/*.json` or from a
   replay run of the same code the benchmark uses.

## Determinism

- The engine draws from `numpy.random.default_rng([seed, step])`, so the same
  seed and inputs give the same run.
- All strategies in one benchmark seed share those draws (common random numbers).
- The particle filter uses `default_rng([seed, 7001])`.
- `tests/test_control.py` and `tests/test_engine.py` check replay equality.

## Dispatch loop (one step)

1. `Planner.prepare` computes P30/P60, distance to flame, slope, cross-wind axis,
   a value map `P60 + 0.02 + 3 * WUI` and a predicted arrival time per cell.
2. Ring radius: a feasible ring if the estimate allows one, else the radius the
   first crew can reach. The verdict is stored and logged.
3. Idle crews take an arc of the ring (`assign_arcs`). A closable ring uses the
   full perimeter. An unclosable ring gives each crew only the cells within 50
   degrees of the downwind direction, because line behind the fire stops spread
   that has already passed. Arcs are re-planned when the ring grows or the wind
   turns by 30 degrees.
4. If no ring cell is free, `Planner.choose` searches contour bands 2, 3, 5 and 7
   cells from the flame and scores segments by value, anchor bonus and travel.
   `Planner.intercept` is an alternative that cuts where the predicted arrival
   time is later than the crew's travel plus cutting time. It is kept for study
   and is not the default, because it burned more area in the benchmark.
5. `runner.advance` moves each crew along its A* path, then cuts or wets one cell
   per load unit. Load runs out: aerial crews go to their hub, hand and dozer
   crews refill on the line and rest for their cooldown.
6. Claimed cells are masked, so two units never cut the same cell. The halted
   budget (24 crew-hours) is checked every step.
7. `sim.step()` advances the fire.

## Containment check

`Simulation.contained()` floods the open cells from the map edge. The fire is
contained only when no burning cell can be reached. A partial firebreak does not
count.

## API

| route | payload |
| --- | --- |
| `/api/summary` | Terrain, cover, roads, WUI, benchmark table, paired tests, feasibility verdict, BLACKOUT report, model scores |
| `/api/replay?case=&seed=` | Frames and decisions for all three strategies |
| `/api/forecast?case=&seed=&strategy=&step=` | P30/P60 plus low/high under a perturbed wind (a sensitivity band, not a confidence interval) |
| `/api/blind?sector=&step=` | Saved BLIND01/02 probabilities |
| `/api/brief?case=&seed=` | Incident brief: metrics, decisions, versions, caveats |

Bad input returns 400 with an `error` field. The server binds to localhost by
default and fetches nothing from the internet.
