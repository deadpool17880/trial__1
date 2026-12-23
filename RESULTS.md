# Results

`make bench SEED=42`: 30 seeds, hectares, 24 crew-hour budget.

## standard

| plan | mean | median | p10 | p90 | min | max | contained | crew h |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none | 1009 | 1017 | 847 | 1136 | 779 | 1233 | 0 | 0.0 |
| naive | 986 | 996 | 831 | 1128 | 725 | 1214 | 0 | 24.3 |
| ours | 820 | 790 | 634 | 1013 | 433 | 1091 | 0 | 24.3 |

Ours minus none: -190 ha, 95% CI -225 to -156, paired sign-flip p=5e-05, dz=-1.92.
Ours minus naive: -167 ha, 95% CI -203 to -131, paired sign-flip p=5e-05, dz=-1.61.

## stress

| plan | mean | median | p10 | p90 | min | max | contained | crew h |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none | 1132 | 1142 | 1023 | 1244 | 961 | 1324 | 0 | 0.0 |
| naive | 1044 | 1022 | 916 | 1185 | 826 | 1263 | 0 | 24.3 |
| ours | 1045 | 1030 | 941 | 1169 | 856 | 1240 | 0 | 24.4 |

Ours minus none: -86 ha, 95% CI -108 to -67, paired sign-flip p=5e-05, dz=-1.49.
Ours minus naive: 1 ha, 95% CI -18 to 18, paired sign-flip p=0.94, dz=0.01.

## Blackout, CAL01 steps 54 and 66 held out, 30min

`make blackout SEED=42 LAG=20`

| model | Brier | log loss | PR-AUC | WUI false alarm |
| --- | --- | --- | --- | --- |
| ours | 0.0540 | 0.2202 | 0.197 | 0.000 |
| ensemble_only | 0.0542 | 0.2223 | 0.187 | 0.000 |
| no_sensor_ensemble | 0.0552 | 0.2095 | 0.117 | 0.000 |
| extrapolation | 0.0573 | 0.2362 | 0.053 | 0.000 |
| constant_rate | 0.0571 | 0.2339 | 0.060 | 0.000 |
| persistence | 0.0600 | 0.4165 | 0.060 | 0.000 |

## Blackout, CAL01 steps 54 and 66 held out, 60min

`make blackout SEED=42 LAG=20`

| model | Brier | log loss | PR-AUC | WUI false alarm |
| --- | --- | --- | --- | --- |
| ours | 0.0889 | 0.3229 | 0.317 | 0.000 |
| ensemble_only | 0.0904 | 0.3274 | 0.287 | 0.000 |
| no_sensor_ensemble | 0.0894 | 0.2966 | 0.226 | 0.000 |
| extrapolation | 0.0972 | 0.3516 | 0.091 | 0.000 |
| constant_rate | 0.0965 | 0.3468 | 0.107 | 0.000 |
| persistence | 0.1066 | 0.7387 | 0.107 | 0.000 |

## Blackout, SIMULATED sectors, 30min

`make blackout SEED=42 LAG=20`

| model | Brier | log loss | PR-AUC | WUI false alarm |
| --- | --- | --- | --- | --- |
| ours | 0.0276 | 0.0990 | 0.320 | 0.001 |
| ensemble_only | 0.0275 | 0.0991 | 0.319 | 0.000 |
| no_sensor_ensemble | 0.0324 | 0.1290 | 0.116 | 0.000 |
| extrapolation | 0.0339 | 0.1501 | 0.040 | 0.000 |
| constant_rate | 0.0338 | 0.1517 | 0.035 | 0.000 |
| persistence | 0.0349 | 0.2426 | 0.035 | 0.000 |

## Blackout, SIMULATED sectors, 60min

`make blackout SEED=42 LAG=20`

| model | Brier | log loss | PR-AUC | WUI false alarm |
| --- | --- | --- | --- | --- |
| ours | 0.0446 | 0.1502 | 0.519 | 0.011 |
| ensemble_only | 0.0443 | 0.1500 | 0.522 | 0.008 |
| no_sensor_ensemble | 0.0593 | 0.2075 | 0.214 | 0.005 |
| extrapolation | 0.0645 | 0.2494 | 0.073 | 0.000 |
| constant_rate | 0.0642 | 0.2510 | 0.069 | 0.000 |
| persistence | 0.0688 | 0.4769 | 0.069 | 0.000 |

## Spread model, held-out regimes (60 min)

`make train SEED=42`

| regime | AUC | Brier | distance-only Brier |
| --- | --- | --- | --- |
| strong_wind | 0.978 | 0.0315 | 0.0486 |
| very_dry | 0.975 | 0.0457 | 0.0602 |
| steep | 0.966 | 0.0454 | 0.0572 |

Blackout and model scores are point estimates without confidence intervals.
