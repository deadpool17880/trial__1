# Engineering audit

This file records what the repository contained, what was wrong, and what changed.
It covers the eight rubric areas. Every number below comes from a file this
repository writes (`data/*.json`, `RESULTS.md`, `artifacts/eval_summary.json`) or
from `pytest`.

Scope: `fire/fireline` at commit `1c9bfbe`, plus the containment work in this
change. The audit is written after reading the files, not from the pitch.

## 1. Data quality and preprocessing

| item | finding |
| --- | --- |
| `fireline/io/schemas.py` | Column contract, 4096 unique cell ids, 0-1 ranges, packet arrival not before the event, no duplicate measurement key. |
| `fireline/io/clean.py` | Coerces types, repairs nodata, then raises if elevation, fuel or moisture is still non-finite. |
| `fireline/io/build.py` | Audits duplicates, sentinels and unit mixes into `data/provenance.json`. |
| Weakness found | Crew load could go negative, so a unit suppressed without limit. Fixed in `control/runner.py` (one load unit per cut cell). |
| Weakness found | Non-finite terrain and transitions passed validation. Fixed with `require_finite`. |
| Weakness found | A weather packet without `speed_unit` was accepted. Now rejected. |
| Open | No water layer, no CRS, one `forest` class covers Shola, weather and hotspots are coarse pixels. Nothing can be re-derived; there are no source rasters. |

## 2. Predictive model

| item | finding |
| --- | --- |
| `fireline/models/features.py` | 14 spatial features: distance to flame, 3 neighbourhood burning densities, upwind fire at 0 and ±35 degrees, fuel, moisture, relief, wind, humidity. |
| `fireline/models/net.py` | Two hidden layers (32, 32, tanh). Head 1 is P(affected within 30 min). Head 2 is the conditional hazard for 30-60 min, so P60 = P30 + (1 - P30) * h. P60 >= P30 by construction. |
| `fireline/models/train.py` | Train on the `train` regime, score on strong wind, very dry and steep. Distance-only network as the reference. |
| Weakness found | No baseline beyond distance-only, and no calibration report. Both exist now: `models/metrics.py` reports AUC, Brier, log loss, reliability, and `paired_intervals` gives bootstrap CIs. |
| Measured | Held-out AUC 0.966-0.978; AUC gain over distance-only 0.014-0.032, interval above zero in all three regimes. |
| Open | Synthetic labels only. The model learns our own engine, so the gain is not evidence of real-world skill. |

## 3. Simulation logic

| item | finding |
| --- | --- |
| `fireline/physics/spread.py` | `edge_probability = 1 - exp(-base_rate * fuel * wind * slope * (100 m / distance))`. Wind is `exp(wind_ms * (0.045 + 0.131 * (cos - 1)))`. Slope is `exp(0.078 * clip(angle, -30, 40))`. Moisture uses Rothermel's damping polynomial. |
| `fireline/physics/engine.py` | Cellular automaton over 8 neighbours, 5- or 7-step burn duration, diagonal leak guard, spotting, water and control line as solid cells. Random draws keyed by `(seed, step)`. |
| `fireline/physics/spotting.py` | Up to 3 cells downwind at 20 degrees jitter, only above 5 m/s wind. |
| Tests | `test_spread.py`, `test_engine.py`, `test_physics_invariants.py`: directional wind, uphill and downhill, wet and dry fuel, barriers, diagonal propagation, spotting, extinction, replay, state conservation. |
| Open | "Rothermel-inspired", not the Rothermel equations. The constants are fitted to CAL01 or assumed; the file says which. |

## 4. Resource allocation and coordination

| item | finding |
| --- | --- |
| `fireline/control/crews.py` | Six supplied units, assumed types (2 aerial, 2 dozer, 2 hand), state machine idle -> travelling -> cutting -> returning -> refilling -> rotating. |
| `fireline/control/routing.py` | A* with road speed on roads, off-road speed elsewhere, up to 1.5x on a steep uphill step. |
| `fireline/control/planner.py` | Risk score `P60 + 0.02 + 3 * WUI density`, ring arcs assigned per unit, anchor bonus for barriers, roads and existing line, deconfliction through a claimed mask. |
| Weakness found | The ring radius came from a travel heuristic with no estimate of whether the ring could be finished. Nothing in the log said the plan was impossible. |
| Change | `fireline/control/feasibility.py` estimates a full work cycle per crew (drive out, cut a full load, refill, rest, drive back), compares the perimeter with the fire arrival time, and writes the verdict into every closing decision. |
| Measured | The standard ring is not closable: 40 cells needed, about 13 steps at best, fire arrives at step 8. One of 30 seeds is judged closable. |
| Open | The estimate is an upper bound. It cannot make the unit set larger. |

## 5. Burned area and containment

| item | finding |
| --- | --- |
| `fireline/bench.py` | 30 seeds, three strategies, common random numbers, paired bootstrap intervals, sign-flip p-values. |
| Measured, standard | none 1009 ha, naive 965 ha, ours 841 ha. Ours minus naive -124 ha, CI -147 to -101, p=5e-05, 29 of 30 seeds better. |
| Measured, stress | none 1132 ha, naive 1027 ha, ours 1006 ha. Ours minus naive -22 ha, CI -45 to +1, p=0.079. Not significant. |
| Containment | 0 of 30 runs contain the fire in either case. |
| Change | `fireline/containment.py` (`make boundary`) sweeps the spread rate only, and reports where the same six units do close a ring: 10 of 10 at 0.06 cells per step, 4 of 10 at 0.17, 2 of 10 at 0.32, 0 of 10 at 0.45 and above. |

## 6. Resource consumption and travel

Tracked per run: crew-hours, travel metres, line metres, water cells, refill and
rotation counts, units used, cost, priority cells burned. Standard case, ours:
24.3 crew-hours, 50.5 km travel, 5120 m of line, 4.0 refills, 3.3 ha saved per
100 m of firebreak, 1.7 priority cells saved.

Weakness found: the crew-hour cap and the refill cycle were not visible in the
result object. They are now printed in `RESULTS.md` and in the JSON.

## 7. Adaptability and BLACKOUT

| item | finding |
| --- | --- |
| `fireline/blackout/filter.py` | 384-particle filter, tempered likelihood (0.1), resampling when effective sample size falls below half, 8% speed jitter on resample. |
| `fireline/blackout/packets.py` | `available_step = max(supplied, event + min lag)`. Every accessor returns only what has arrived by `now`. Sensor model is a 10-bin histogram per class fitted on CAL01 steps 18-42. |
| `fireline/blackout/predict.py` | Logistic calibration per horizon on three features, P60 forced above P30. |
| Weakness found | The Brier score had no interval. Added: bootstrap over held-out cells. |
| Measured | CAL01 held-out 60 min: Brier 0.0889 (CI 0.0842-0.0936), PR-AUC 0.317. Sensor assimilation beats the no-sensor ensemble on Brier but not on log loss at 60 min. |
| Open | BLIND01/02 have no truth, so they are unscored. The synthetic sectors use our own engine, which flatters the filter. |

## 8. Packaging, dashboard and reliability

| item | finding |
| --- | --- |
| `fireline/api/server.py` | Standard-library server, four JSON routes, local only. |
| `fireline/api/data.py` | Every UI number comes from `data/*.json` or a replay run, not from hard-coded values. |
| `fireline/ui/index.html` | Grid, forecast, crews, decisions, benchmark table, BLACKOUT view, incident brief download. |
| Weakness found | Nothing checked that the UI data load stays offline. It does: no fetch of outside hosts, no network at import. |
| Open | The dashboard was not re-checked in a browser in this change. |

## 9. Second algorithmic pass: containment geometry

| item | finding |
| --- | --- |
| Dispatch log | Crews spent most of the shift driving. Aerial unit U1 cut line on the west arc while the fire ran east. The fixed ring arcs put work behind the fire, where it cannot reduce the final area. |
| Fix | `Planner.assign_arcs` gives arcs only inside a 50-degree half-sector around the downwind direction when no ring is closable. A closable ring still gets the full perimeter, so closure stays possible. Arcs are re-planned when the ring grows or the wind turns by 30 degrees. |
| Measured | Standard 830 to 740 ha, stress 993 to 891 ha on the same 30 seeds. Ours minus naive: standard -226 ha (p=5e-05, 30/30), stress -136 ha (p=5e-05, 28/30). Travel fell from 50.5 to 49.1 km in the standard case; line rose from 5120 to 5937 m. |
| Ablation | Full-ring arcs: 830 / 993 ha. Free choice of ring cells: 740 / 972 ha. Head sector: 740 / 891 ha. The stress case needs the sector. |
| New module | `control/arrival.py` turns P30 into a median arrival time per cell. It is used by the optional interception plan and tested in `tests/test_arrival.py`. |
| Negative result | Interception as the default geometry cut more line but burned more area: 976 ha against 836 ha on 8 seeds. The planner keeps the ring plan and reports the failure. |
| Containment | Still 0 of 30 in both cases. `feasibility` now says a 40-cell ring needs 14 steps and the fire arrives at step 8. Staging the same units 5 cells from the ignition still fails: a 24-cell ring needs 6 steps and the fire arrives at step 5. The limit is construction rate, not only response distance. |
| Metrics | `models/metrics.py` now reports PR-AUC, precision, recall, F1 and the four confusion counts at 0.5, next to AUC, Brier and ECE. |

## 10. Judge checklist, checked item by item

| Item | Where it lives | Measured evidence |
| --- | --- | --- |
| Where the fire starts (risk/hotspot scoring) | `fireline/ignition.py`, `make risk`, `/api/ignition`, Model tab | Logistic fit on the supplied transitions: AUC 0.845, Brier 0.113 on 36 held-out scenarios. Combined index on held-out detections: AUC 0.445, so it ranks sparks, not spread. Both numbers are printed. |
| Weather changes mid-fight | `physics/weather.py` shift schedule, `bench.py` cases | Wind veer, gust and humidity drop change the spread kernel at the step they occur. Three benchmark cases, including a 180-degree reversal at step 12. |
| Real crew limits and roads | `control/crews.py`, `routing.py`, `runner.py` | Six units, road and off-road speeds, up to 1.5x uphill, finite load per cell, refill and cooldown, 24 crew-hour cap. Travel 48-50 km per run is reported. |
| Protect what matters most | `io/layers.py` priority, `planner.py` value and anchor bonus | Homes 1.0, tea estates 0.6; ridge cells give a 1.5 anchor bonus, not a value. Priority cells saved: 7.7 stress, 7.4 wind, against 2.8 and 0.1 for naive. Cost: stress area 891 to 972 ha. |
| A/B proof | `bench.py`, `data/benchmark.json`, RESULTS.md | none / naive / ours on 30 paired seeds in three cases. Standard -226 ha (p=5e-05, 30/30), stress -55 ha (p=0.001, 23/30), wind shift -269 ha (p=5e-05, 30/30). |
| Bad or missing information | `blackout/` particle filter, lag reports | CAL01 held-out 60-min Brier 0.0889 at lag 20, 0.0879 at lag 30, 0.0961 at lag 40. No truth for BLIND01/02, so they are predicted and not scored. |
| Honest caveats | `docs/LIMITATIONS.md`, provenance, dashboard footer | Synthetic layers, no CRS, coarse weather and hotspots, no Shola class, assumed crew types, zero containment in the benchmark, ignition index below chance on spread. |
