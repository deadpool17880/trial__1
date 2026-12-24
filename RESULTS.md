# Results

`make bench SEED=42`: 30 seeds, hectares, 24 crew-hour budget. Every strategy sees the same seed, terrain, ignition and weather shift. `held` is the number of seeds where the fire was contained, `closed` the median containment time, `ring` the share of the containment ring that was lined at the end.

## standard

| plan | mean | median | p10 | p90 | held | closed | crew h | travel km | line m | refills |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none | 1009 | 1017 | 847 | 1136 | 0/30 | - | 0.0 | 0.0 | 0 | 0.0 |
| naive | 965 | 957 | 824 | 1122 | 0/30 | - | 24.4 | 60.7 | 1823 | 4.1 |
| ours | 702 | 688 | 551 | 870 | 0/30 | - | 24.4 | 49.9 | 5617 | 3.9 |

Ours minus none: -308 ha, 95% CI -341 to -274, paired sign-flip p=5e-05, dz=-3.20, 30/30 seeds better.
Ours minus naive: -263 ha, 95% CI -302 to -225, paired sign-flip p=5e-05, dz=-2.41, 30/30 seeds better.
Seed-level 95% CI of mean burned ha over 30 seeds: none 969 to 1047, naive 918 to 1008, ours 662 to 741.

## stress

| plan | mean | median | p10 | p90 | held | closed | crew h | travel km | line m | refills |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none | 1132 | 1142 | 1023 | 1244 | 0/30 | - | 0.0 | 0.0 | 0 | 0.0 |
| naive | 1027 | 1016 | 905 | 1185 | 0/30 | - | 24.2 | 57.3 | 2590 | 4.1 |
| ours | 949 | 970 | 835 | 1079 | 0/30 | - | 24.2 | 47.7 | 6100 | 4.1 |

Ours minus none: -183 ha, 95% CI -205 to -160, paired sign-flip p=5e-05, dz=-2.80, 30/30 seeds better.
Ours minus naive: -78 ha, 95% CI -106 to -48, paired sign-flip p=0.00015, dz=-0.95, 25/30 seeds better.
Seed-level 95% CI of mean burned ha over 30 seeds: none 1098 to 1162, naive 985 to 1067, ours 911 to 983.

## wind_shift_180

| plan | mean | median | p10 | p90 | held | closed | crew h | travel km | line m | refills |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none | 1033 | 1042 | 915 | 1157 | 0/30 | - | 0.0 | 0.0 | 0 | 0.0 |
| naive | 1007 | 1025 | 847 | 1134 | 0/30 | - | 24.4 | 61.8 | 1353 | 4.1 |
| ours | 636 | 622 | 450 | 874 | 0/30 | - | 24.3 | 51.0 | 5463 | 3.9 |

Ours minus none: -397 ha, 95% CI -439 to -356, paired sign-flip p=5e-05, dz=-3.35, 30/30 seeds better.
Ours minus naive: -371 ha, 95% CI -412 to -330, paired sign-flip p=5e-05, dz=-3.20, 30/30 seeds better.
Seed-level 95% CI of mean burned ha over 30 seeds: none 996 to 1068, naive 965 to 1044, ours 577 to 693.

## Resources and travel

`data/raw/core_reference/resources.csv` is the only source for crew type, base, hub, road and off-road speed, capacity, cooldown and refill time. `fireline.control.crews.validate_resources` rejects a bad sheet.

Standard case, ours: 6 of 6 units used, 49.9 km driven, 5617 m of line cut, 3.9 hub refills per run, 5.5 ha saved per 100 m of firebreak, 6.4 priority cells saved against no action.

A step costs road speed on a road cell and off-road speed elsewhere, times up to 1.5 on a steep uphill ghat step. Every crew uses one unit of its load per cell of line, so no crew suppresses without limit. Aerial crews drive to their hub when empty and refill. Hand and dozer crews, whose sheet refill time is zero, refill on the line and then rest for their cooldown.

## Closing phase: why the fire is still not contained

The planner works in two geometries. When the feasibility check marks the ring closable, every unit takes an arc of the full ring, so a closed perimeter is possible. When no ring is closable, the plan changes: each unit takes only the cells within 50 degrees of the downwind direction, because a line behind the fire stops spread that has already passed. Crews are re-assigned when the ring grows or the wind turns by 30 degrees or more. Containment keeps the standard meaning: no burning cell can reach open ground without crossing control line, water or a non-burnable barrier.

The crews cut about 56 cells of line in the 6 hours. A ring at radius 12 needs 96. The fire reaches radius `r` after about `2r` steps, and a ring of that size takes about `9 + 4r` steps, because the crews spend about 9 steps driving out and average about 2 cells of line per step. `9 + 4r` is never below `2r`, so the ring is never finished before the fire arrives.

The head-sector plan cuts burned area, not closure. Measured on the same seeds, the full-ring arcs of the previous build burned 830 ha in the standard case and 993 ha in the stress case. The head-sector plan burns 740 ha and 891 ha, and saves more priority cells. The cost is that a ring is no longer attempted, so a fire that could just be enclosed by a lucky seed is now left partly open.

What would change it, largest effect first:
- More units, or units staged near the fire.
- Aerial units that lay retardant line instead of water, which expires after 6 steps.

Both change the supplied resources, so neither is in the benchmark.

`fireline.control.feasibility` puts that argument in numbers. One work cycle per crew is: drive out, cut a full load, refill, rest. Travel counts twice per load. With no travel at all the crews could cut about 207 cells in 36 steps; they cut about 56 in practice, because they wait, drive and rest.

Example verdict, standard case: `ring r=5 can be lined in 16 steps at best, but the fire arrives at step 8`. The estimate marks 1 of 30 seeds as closable. When no ring is closable the planner keeps the cheap chase and writes the reason into every closing decision, so the log shows an unclosable ring instead of a silent failure.

## Containment boundary

`make boundary` changes one physical constant, the spread rate, and nothing else. The terrain, ignition, weather, units and budget stay at their supplied values. A held run means a built control line held the fire in, so a fire that burns itself out does not count.

| base rate | cells/step | none ha | naive ha | ours ha | line held | line m | slack | ring |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.10 | 0.06 | 5 | 4 | 5 | 10/10 | 4440 | 16 | 40 |
| 0.20 | 0.17 | 35 | 18 | 29 | 4/10 | 5500 | 8 | 40 |
| 0.30 | 0.32 | 126 | 87 | 88 | 2/10 | 6210 | 5 | 40 |
| 0.40 | 0.45 | 283 | 201 | 199 | 0/10 | 6660 | 2 | 40 |
| 0.55 | 0.54 | 572 | 472 | 362 | 0/10 | 6420 | -4 | 40 |
| 0.80 | 0.65 | 1000 | 950 | 747 | 0/10 | 6030 | -6 | 40 |

Read it as a sensitivity sweep, not as a set of real regimes: a lower base rate stands in for a slower, less intense fire. It marks where the same six units and the same planner start to close a ring.

## Blackout, CAL01 steps 54 and 66 held out, 30min

`make blackout SEED=42 LAG=20`

| model | Brier | Brier 95% CI | log loss | PR-AUC | WUI false alarm |
| --- | --- | --- | --- | --- | --- |
| ours | 0.0540 | 0.0500 to 0.0581 | 0.2202 | 0.197 | 0.000 |
| ensemble_only | 0.0542 | 0.0503 to 0.0584 | 0.2223 | 0.187 | 0.000 |
| no_sensor_ensemble | 0.0552 | 0.0508 to 0.0595 | 0.2095 | 0.117 | 0.000 |
| extrapolation | 0.0573 | 0.0527 to 0.0617 | 0.2362 | 0.053 | 0.000 |
| constant_rate | 0.0571 | 0.0524 to 0.0616 | 0.2339 | 0.060 | 0.000 |
| persistence | 0.0600 | 0.0551 to 0.0650 | 0.4165 | 0.060 | 0.000 |

## Blackout, CAL01 steps 54 and 66 held out, 60min

`make blackout SEED=42 LAG=20`

| model | Brier | Brier 95% CI | log loss | PR-AUC | WUI false alarm |
| --- | --- | --- | --- | --- | --- |
| ours | 0.0889 | 0.0842 to 0.0936 | 0.3229 | 0.317 | 0.000 |
| ensemble_only | 0.0904 | 0.0858 to 0.0951 | 0.3274 | 0.287 | 0.000 |
| no_sensor_ensemble | 0.0894 | 0.0845 to 0.0946 | 0.2966 | 0.226 | 0.000 |
| extrapolation | 0.0972 | 0.0920 to 0.1029 | 0.3516 | 0.091 | 0.000 |
| constant_rate | 0.0965 | 0.0911 to 0.1024 | 0.3468 | 0.107 | 0.000 |
| persistence | 0.1066 | 0.1005 to 0.1138 | 0.7387 | 0.107 | 0.000 |

## Blackout, SIMULATED sectors, 30min

`make blackout SEED=42 LAG=20`

| model | Brier | Brier 95% CI | log loss | PR-AUC | WUI false alarm |
| --- | --- | --- | --- | --- | --- |
| ours | 0.0276 | 0.0267 to 0.0284 | 0.0990 | 0.320 | 0.001 |
| ensemble_only | 0.0275 | 0.0267 to 0.0284 | 0.0991 | 0.319 | 0.000 |
| no_sensor_ensemble | 0.0324 | 0.0313 to 0.0335 | 0.1290 | 0.116 | 0.000 |
| extrapolation | 0.0339 | 0.0326 to 0.0351 | 0.1501 | 0.040 | 0.000 |
| constant_rate | 0.0338 | 0.0325 to 0.0350 | 0.1517 | 0.035 | 0.000 |
| persistence | 0.0349 | 0.0336 to 0.0363 | 0.2426 | 0.035 | 0.000 |

## Blackout, SIMULATED sectors, 60min

`make blackout SEED=42 LAG=20`

| model | Brier | Brier 95% CI | log loss | PR-AUC | WUI false alarm |
| --- | --- | --- | --- | --- | --- |
| ours | 0.0446 | 0.0437 to 0.0456 | 0.1502 | 0.519 | 0.011 |
| ensemble_only | 0.0443 | 0.0434 to 0.0453 | 0.1500 | 0.522 | 0.008 |
| no_sensor_ensemble | 0.0593 | 0.0580 to 0.0606 | 0.2075 | 0.214 | 0.005 |
| extrapolation | 0.0645 | 0.0630 to 0.0659 | 0.2494 | 0.073 | 0.000 |
| constant_rate | 0.0642 | 0.0626 to 0.0657 | 0.2510 | 0.069 | 0.000 |
| persistence | 0.0688 | 0.0670 to 0.0707 | 0.4769 | 0.069 | 0.000 |

## Blackout, packet lag 30 minutes

`make blackout LAG=30`: CAL01 steps 54 and 66 held out.

| horizon | model | Brier | log loss | PR-AUC |
| --- | --- | --- | --- | --- |
| 30min | ours | 0.0560 | 0.2163 | 0.160 |
| 30min | ensemble_only | 0.0560 | 0.2176 | 0.150 |
| 30min | no_sensor_ensemble | 0.0552 | 0.2095 | 0.122 |
| 30min | extrapolation | 0.0572 | 0.2347 | 0.052 |
| 30min | constant_rate | 0.0571 | 0.2339 | 0.060 |
| 30min | persistence | 0.0600 | 0.4165 | 0.060 |
| 60min | ours | 0.0879 | 0.2960 | 0.302 |
| 60min | ensemble_only | 0.0882 | 0.2986 | 0.288 |
| 60min | no_sensor_ensemble | 0.0899 | 0.2975 | 0.227 |
| 60min | extrapolation | 0.0970 | 0.3496 | 0.088 |
| 60min | constant_rate | 0.0965 | 0.3468 | 0.107 |
| 60min | persistence | 0.1066 | 0.7387 | 0.107 |

## Blackout, packet lag 40 minutes

`make blackout LAG=40`: CAL01 steps 54 and 66 held out.

| horizon | model | Brier | log loss | PR-AUC |
| --- | --- | --- | --- | --- |
| 30min | ours | 0.0569 | 0.2361 | 0.120 |
| 30min | ensemble_only | 0.0570 | 0.2380 | 0.118 |
| 30min | no_sensor_ensemble | 0.0554 | 0.2114 | 0.120 |
| 30min | extrapolation | 0.0572 | 0.2351 | 0.052 |
| 30min | constant_rate | 0.0571 | 0.2339 | 0.060 |
| 30min | persistence | 0.0600 | 0.4165 | 0.060 |
| 60min | ours | 0.0961 | 0.3544 | 0.220 |
| 60min | ensemble_only | 0.0981 | 0.3590 | 0.193 |
| 60min | no_sensor_ensemble | 0.0901 | 0.3005 | 0.231 |
| 60min | extrapolation | 0.0970 | 0.3493 | 0.089 |
| 60min | constant_rate | 0.0965 | 0.3468 | 0.107 |
| 60min | persistence | 0.1066 | 0.7387 | 0.107 |

## Spread model, held-out regimes (60 min)

`make train SEED=42`

| regime | AUC | AUC 95% CI | PR-AUC | Brier | Brier skill | FAR | distance-only Brier | AUC gain 95% CI | Brier gain 95% CI |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strong_wind | 0.978 | 0.974 to 0.981 | 0.809 | 0.0315 | 0.584 | 0.016 | 0.0486 | 0.024 to 0.032 | 0.0148 to 0.0192 |
| very_dry | 0.975 | 0.973 to 0.979 | 0.883 | 0.0457 | 0.659 | 0.035 | 0.0602 | 0.014 to 0.018 | 0.0125 to 0.0166 |
| steep | 0.966 | 0.962 to 0.970 | 0.793 | 0.0454 | 0.547 | 0.034 | 0.0572 | 0.017 to 0.024 | 0.0096 to 0.0140 |

Intervals are percentile bootstrap over held-out cells, 1000 draws, paired against the distance-only model. An AUC gain interval above zero means the rank gain is not noise.

## Verification

- `make check` passes: 165 tests passed, 1 skipped (audio optional).
- `make audit` passes: available_step <= checkpoint packet gating holds for CAL01, BLIND01, BLIND02.
- BLIND01 and BLIND02: forecasts written, not scored (no truth supplied).
- Ignition: scenario-level transition model AUC 0.845 is distinct from the held-out 8x8 block index AUC 0.445.

## Limits

- All supplied data is synthetic, so nothing here is validated against a real fire.
- The plan does not contain this benchmark fire: zero contained runs in all three cases. The feasibility estimate in RESULTS.md states why.
- At a near-static fire the head-sector plan burns more than a naive attack next to the flame (29 ha against 18 ha at 0.17 cells per step).
- BLIND01 and BLIND02 have no truth, so they are predicted but not scored.
- Blackout intervals are bootstrap over held-out cells; the filter-seed spread is a range, not an interval.
- The dispatch probe spans a few seeds and two held-out CAL01 steps, not a full season.
