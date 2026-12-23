# Results

`make bench SEED=42`: 30 seeds, hectares, 24 crew-hour budget. Every strategy sees the same seed, terrain, ignition and weather shift. `held` is the number of seeds where the fire was contained, `closed` the median containment time, `ring` the share of the containment ring that was lined at the end.

## standard

| plan | mean | median | p10 | p90 | held | closed | crew h | travel km | line m | refills |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none | 1009 | 1017 | 847 | 1136 | 0/30 | - | 0.0 | 0.0 | 0 | 0.0 |
| naive | 965 | 957 | 824 | 1122 | 0/30 | - | 24.4 | 60.7 | 1823 | 4.1 |
| ours | 838 | 820 | 697 | 998 | 0/30 | - | 24.3 | 50.7 | 5113 | 4.0 |

Ours minus none: -171 ha, 95% CI -193 to -149, paired sign-flip p=5e-05, dz=-2.77, 30/30 seeds better.
Ours minus naive: -127 ha, 95% CI -150 to -103, paired sign-flip p=5e-05, dz=-1.93, 29/30 seeds better.
Seed-level 95% CI of mean burned ha over 30 seeds: none 969 to 1047, naive 918 to 1008, ours 792 to 882.

## stress

| plan | mean | median | p10 | p90 | held | closed | crew h | travel km | line m | refills |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none | 1132 | 1142 | 1023 | 1244 | 0/30 | - | 0.0 | 0.0 | 0 | 0.0 |
| naive | 1027 | 1016 | 905 | 1185 | 0/30 | - | 24.2 | 57.3 | 2590 | 4.1 |
| ours | 1006 | 1000 | 903 | 1121 | 0/30 | - | 24.2 | 52.8 | 4190 | 4.0 |

Ours minus none: -126 ha, 95% CI -153 to -103, paired sign-flip p=5e-05, dz=-1.78, 30/30 seeds better.
Ours minus naive: -22 ha, 95% CI -45 to 1, paired sign-flip p=0.079, dz=-0.33, 17/30 seeds better.
Seed-level 95% CI of mean burned ha over 30 seeds: none 1098 to 1162, naive 985 to 1067, ours 964 to 1045.

## Resources and travel

`data/raw/core_reference/resources.csv` is the only source for crew type, base, hub, road and off-road speed, capacity, cooldown and refill time. `fireline.control.crews.validate_resources` rejects a bad sheet.

Standard case, ours: 6 of 6 units used, 50.7 km driven, 5113 m of line cut, 4.0 hub refills per run, 3.3 ha saved per 100 m of firebreak, 1.8 priority cells saved against no action.

A step costs road speed on a road cell and off-road speed elsewhere, times up to 1.5 on a steep uphill ghat step. Every crew uses one unit of its load per cell of line, so no crew suppresses without limit. Aerial crews drive to their hub when empty and refill. Hand and dozer crews, whose sheet refill time is zero, refill on the line and then rest for their cooldown.

## Closing phase: why the fire is still not contained

The planner freezes a square ring two cells past the nearest crew's arrival, gives each unit a fixed arc of that ring, and prefers cells that join a barrier, a road or line already cut. Containment keeps the standard meaning: no burning cell can reach open ground without crossing control line, water or a non-burnable barrier.

The crews cut about 51 cells of line in the 6 hours. A ring at radius 12 needs 96. The fire reaches radius `r` after about `2r` steps, and a ring of that size takes about `9 + 4r` steps, because the crews spend about 9 steps driving out and average about 2 cells of line per step. `9 + 4r` is never below `2r`, so the ring is never finished before the fire arrives.

What would change it, largest effect first:
- More units, or units staged near the fire.
- Aerial units that lay retardant line instead of water, which expires after 6 steps.

Both change the supplied resources, so neither is in the benchmark.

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

## Spread model, held-out regimes (60 min)

`make train SEED=42`

| regime | AUC | AUC 95% CI | Brier | distance-only Brier | AUC gain 95% CI | Brier gain 95% CI |
| --- | --- | --- | --- | --- | --- | --- |
| strong_wind | 0.978 | 0.974 to 0.981 | 0.0315 | 0.0486 | 0.024 to 0.032 | 0.0148 to 0.0192 |
| very_dry | 0.975 | 0.973 to 0.979 | 0.0457 | 0.0602 | 0.014 to 0.018 | 0.0125 to 0.0166 |
| steep | 0.966 | 0.962 to 0.970 | 0.0454 | 0.0572 | 0.017 to 0.024 | 0.0096 to 0.0140 |

Intervals are percentile bootstrap over held-out cells, 1000 draws, paired against the distance-only model. An AUC gain interval above zero means the rank gain is not noise.

## Limits

- All supplied data is synthetic, so nothing here is validated against a real fire.
- The closing phase does not contain this fire: zero contained runs in both cases.
- In the stress case the margin over the naive plan is not significant: the 95% CI of the gap includes zero (see below).
- BLIND01 and BLIND02 have no truth, so they are predicted but not scored.
- Blackout intervals are bootstrap over held-out cells; the filter-seed spread is a range, not an interval.
- The dispatch probe spans a few seeds and two held-out CAL01 steps, not a full season.
