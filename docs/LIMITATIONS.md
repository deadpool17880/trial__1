# Limitations

Short list. Every item is measured or is a known gap in the supplied data.

## Data

Flags, also in `data/provenance.json` under `flags`:

| flag | meaning |
| --- | --- |
| `synthetic_data` | every supplied layer is synthetic |
| `no_geotiff_dem` | elevation is a 64 x 64 CSV grid, not a DEM raster |
| `no_crs` | no projection; cells have no real-world location |
| `no_osm_roads` | roads are made up by us |
| `no_water_layer` | no water is modelled |
| `shola_not_separated` | Shola and other forest share one class |
| `coarse_weather` | weather is far coarser than the terrain grid |

- All supplied layers are synthetic. No result here is validated against a real
  fire.
- There is no water layer, no projection (CRS) and no source raster to re-derive
  any layer. Cell ids are row-major with row 0 assumed to be the south edge.
- Weather is coarse and snapped to one cell. Hotspots are coarse pixels mapped
  to one 100 m cell, so a hotspot is not resolved inside a pixel.
- One `forest` class covers both ordinary forest and Shola. ESA WorldCover
  cannot separate them.
- Roads and homes (WUI) were added by us. The supplied data has neither.
- Crew types, speeds outside the sheet, and refill behaviour are assumptions.

- The ignition prior and one blackout feature spread detections over 375-1000 m
  footprints. The particle filter, the distance feature and the baselines still use
  the exact cell. Packets carry no pixel size, so all sources are treated alike.
- The ignition prior counts every thermal packet, hot or not.

## Simulation

- The spread model is Rothermel-inspired, not the Rothermel equations. Only
  `base_rate` and the burn steps are fitted to CAL01; the rest are assumptions.
- 100 m cells and 10-minute steps hide sub-cell behaviour: no crown fire, no
  plume, no suppression by aircraft drop pattern.

## Containment

- The six supplied units do not contain the benchmark fire: 0 of 30 runs in both
  cases, and the feasibility estimate says why (a 40-cell ring needs about 15
  steps at best, the fire arrives at step 8).
- A slower fire can be held by a built line in some runs; the counts per rate
  are in `VERIFICATION.md`. The sweep changes one constant and is not a set of
  real weather regimes.
- At 0.17 cells per step the planner burns more than the naive attack (27 ha
  against 18 ha). An earlier 6 ha result depended on reading the simulator's
  spread rate, which was removed.
- Staging the same six units 5 cells from the ignition still does not close the
  ring: the best case needs 6 steps for 24 cells and the fire arrives at step 5.
  Response distance is not the only limit; the construction rate is.
- The feasibility estimate is an upper bound. It can say "not closable", and it
  under-predicts how hard a tight ring is. Slack of 5 to 7 steps held in only 2
  to 4 of 10 runs.
- Aerial units drop water that expires after 6 steps. They cannot lay lasting
  retardant line. This is a resource limit, not a planner bug.

## Ignition risk

- The ignition index is a screening tool. Its model part scores AUC 0.845 on
  held-out scenarios of the supplied transition table, but on held-out fire
  detections the combined index scores AUC 0.470. It ranks sparks, not spread.
- Tea estates and ridges are assumed blocks; the supplied data has no crop or
  building layer. Homes are also assumed.
- Protecting tea estates costs burned area: the stress case rose from 891 to
  972 ha when the tea weight entered the plan. Priority cells saved rose from
  5.1 to 7.7. That is a deliberate trade, not an improvement in area.

## Prediction

- The model is trained on labels from our own engine. Held-out AUC of 0.966 to
  0.978 measures agreement with the engine, not with nature.
- 1500 training rows and 12 epochs: a small network, chosen because it is enough
  for the available data. No evidence that a larger network would help.
- Probabilities are calibrated on the same synthetic distribution they are
  scored on.

## BLACKOUT

- BLIND01 and BLIND02 have no truth. They are predicted at the supplied
  checkpoints and not scored.
- The synthetic blind sectors use our engine and CAL01 noise, which flatters the
  filter. Their scores are optimistic by construction.
- The filter has a conflict and outlier gate, but it never triggers on CAL01,
  so it has no demonstrated benefit. See `VERIFICATION.md` for the scores.
- Packet lag is measured, not fixed: held-out 60-min Brier is 0.0889 at lag 20,
  0.0879 at lag 30 and 0.0961 at lag 40. The lag-30 result is inside the
  cell-bootstrap interval of the lag-20 result, so no gain is claimed for it.
- There is no per-sensor identifier in the supplied packets, so a faulty sensor
  cannot be isolated. Reliability enters only through the quality hint.
- Brier intervals are bootstrap over held-out cells. The filter-seed spread is a
  range, not an interval.
- The dispatch probe covers 2 held-out CAL01 steps over 3 seeds.

## Benchmark and statistics

- 30 seeds, three cases, all on the same synthetic engine. The stress margin
  over the naive plan is small; see `VERIFICATION.md`.
- Pairs are not independent across seeds in a strict sense: all strategies share
  the same random draws, which is what makes the comparison fair, and the
  paired test reflects that.
- Containment boundary uses 10 seeds per rate. Rates near the boundary (0.32 to
  0.45 cells per step) are coarse.

## Dashboard

- The page was not re-checked in a browser in this change. Every value it shows
  comes from the API, and the API tests pass, but the layout is unverified here.
