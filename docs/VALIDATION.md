# Validation

## Test suite

`make test` (`pytest -q` from `fire/fireline`): 141 tests, all pass in about 20 s.
The tests need no network.

| file | what it protects |
| --- | --- |
| `test_data.py` | Schema contract, 4096 cell ids, ranges, packet arrival order, duplicate keys, NaN and Inf rejection, missing `speed_unit` |
| `test_spread.py` | Directional wind, uphill and downhill, wet and dry fuel, fuel density, non-burnable cells, diagonal leak guard |
| `test_engine.py` | State transitions, burn duration, extinction, spotting, replay determinism |
| `test_physics_invariants.py` | Probabilities stay in [0, 1], state counts sum to 4096, monotone responses to wind, slope and moisture |
| `test_control.py` | Crew state machine, load consumption, routing, water expiry, deterministic dispatch, non-duplicate targets |
| `test_resources.py` | Resource sheet validation, budget cap, hub refill loop, finite crew loads |
| `test_feasibility.py` | Perimeter, travel effect on rate, budget, feasible and infeasible verdicts, radius choice, verdict in the decision log |
| `test_arrival.py` | Arrival time from P30, the travel and feasibility masks, head-sector arcs, PR-AUC and confusion counts |
| `test_ignition.py` | Risk stays in [0, 1] and is zero on barriers, detections raise the prior, transition model beats chance on held-out scenarios, priority order homes > tea > ridge (no value) |
| `test_models.py`, `test_models_audit.py` | P60 >= P30, finite probabilities, AUC and calibration on held-out regimes, distance-only reference |
| `test_blackout.py` | Delayed packets never used early, P60 >= P30, score monotonicity, Brier interval |
| `test_blackout_dispatch.py` | Target selection, confidence, revision after a delayed packet |
| `test_bench.py` | Paired statistics, interval coverage, identical seeds across strategies |
| `test_api.py` | Routes, bad input gives 400, page served |
| `test_packaging.py` | Pinned versions match between `requirements.txt` and `pyproject.toml`; the page and API answer over loopback |

## What each claim rests on

| claim | source | check |
| --- | --- | --- |
| Ours beats no action in the standard case | 30 seeds, paired | -270 ha, CI -294 to -245, p=5e-05, 30/30 seeds |
| Ours beats the naive plan in the standard case | 30 seeds, paired | -226 ha, CI -254 to -197, p=5e-05, 30/30 seeds |
| Ours beats the naive plan in the stress case | 30 seeds, paired | -136 ha, CI -169 to -104, p=5e-05, 28/30 seeds |
| Ours beats the naive plan after a 180-degree wind shift | 30 seeds, paired | -269 ha, CI -304 to -235, p=5e-05, 30/30 seeds |
| The suite needs no network | autouse socket guard in `tests/conftest.py` | any outbound connect or host lookup raises; loopback stays open for the API smoke test |
| Lag 30 and lag 40 packets are measured | `make blackout LAG=30`, `LAG=40` | CAL01 held-out 60-min Brier for ours: 0.0889 at lag 20, 0.0879 at lag 30, 0.0961 at lag 40. Lag 40 is worse than lag 20; lag 30 is not (see RESULTS.md) |
| The head-sector plan beats the previous full-ring plan | same 30 seeds, same runs | standard 830 to 740 ha, stress 993 to 891 ha |
| The fire is not contained in the benchmark | 2 cases x 30 seeds | 0 contained runs in both cases |
| The ring is not closable at the benchmark spread rate | `feasibility` verdict | 40 cells needed, about 15 steps at best, fire arrives at step 8 |
| A line does hold at a slower spread | `make boundary` | 10/10 held at 0.06 cells per step, 4/10 at 0.17, 2/10 at 0.32, 0/10 at 0.45 and above |
| Model skill is not only distance | held-out regimes, paired bootstrap | AUC gain 0.014 to 0.032, interval above zero in all three |
| Sensor assimilation helps BLACKOUT | CAL01 steps 54 and 66 held out | 60-min Brier 0.0889 (CI 0.0842 to 0.0936) versus 0.0894 without sensors |
| The system runs offline | CLI, server, tests | Autouse socket guard; any outside connect or lookup raises |
| The ignition model ranks spark likelihood | supplied transitions, 84 train and 36 test scenarios | AUC 0.845, Brier 0.113, base rate 0.197 |
| The ignition index does not rank spread | held-out detections in unseen 8 x 8 blocks | AUC 0.445, top-10% capture 0.076 (below chance, reported) |
| Villages and tea estates are protected first | priority map, same for all strategies | homes 1.0, tea 0.6; priority cells saved 7.7 (stress) and 7.4 (wind) against 2.8 and 0.1 for the naive plan |

## Negative results kept in the repository

- Work-rate weighted ring arcs: better standard burned area (828 ha) but WUI
  cells saved fell from 1.8 to 0.7, and the stress case got worse. Reverted.
- Arrival-time interception as the default geometry: it cut more line (6137 m
  against 5038 m) but burned more area (976 ha against 836 ha on 8 seeds). The
  module stays, the default does not.
- A ring radius chosen at every step: the extra re-planning cost the stress
  margin. Adoption stays at one commit after three steps.
- Re-adopting the ring at every step: cost the stress margin, so adoption is
  limited to one commit after three steps.
- A more precise containment estimate did not change the outcome. The crews are
  short of line, not short of a better plan; `RESULTS.md` says so in numbers.

## Reproduce the numbers

    make data train bench boundary results

Then:

    make eval

`make eval` re-runs the tests and the benchmark and writes
`artifacts/eval_summary.json`, including the blockers it still reports.
