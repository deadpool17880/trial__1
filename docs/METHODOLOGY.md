# Methodology

## 1. Fire propagation

Neighbour ignition probability for a target cell, from the neighbour at offset
`(dr, dc)` of the eight-neighbour stencil:

    distance   = 100 m * hypot(dr, dc)
    wind       = exp(wind_ms * (0.045 + 0.131 * (cos_angle - 1)))
    slope      = exp(0.078 * clip(slope_angle_deg, -30, 40))
    fuel       = load * ((1 - live_share) * dead_damping + live_share * live_factor)
    rate       = base_rate * fuel * wind * slope * (100 m / distance)
    p_ignite   = 1 - exp(-rate)

- `dead_damping` is Rothermel's polynomial `1 - 2.59 r + 5.11 r^2 - 3.52 r^3`
  with `r = clip(moisture / 0.45, 0, 1)`.
- Dead moisture shifts with humidity: `moisture + 0.002 * (RH - 45)`.
- Live moisture is set per land cover (forest 1.0, shrub 0.9, grass 0.6).
- `base_rate` is 0.8. It is fitted to CAL01. The other constants are assumptions
  and are labelled as such in `physics/config.py`.

States are unburned, burning, burned. A burning cell turns burned after 5 steps,
or 7 steps where fuel density is at least 0.6. Control line, water and
non-burnable barriers block spread. Diagonal spread is blocked when both
orthogonal corner cells are solid.

Spotting: probability `0.006` per burning cell per step, only above 5 m/s wind,
1 to 3 cells downwind with 20 degrees jitter.

This is Rothermel-inspired and not the Rothermel equations. The project does not
claim real-world physical accuracy.

## 2. Predictive model

Input features per cell: distance to flame, burning density at radius 1, 3 and 6,
upwind fire density at 0 and ±35 degrees, upwind density times wind, fuel
factor, neighbourhood fuel, dead moisture, relief against the 7 x 7 mean, wind
speed, humidity.

Network: two tanh hidden layers of 32 units. Two outputs. The first is
`p30 = sigmoid(z1)`, the probability of being newly affected within 30 minutes.
The second is `h = sigmoid(z2)`, the conditional hazard for the next 30 minutes
given survival, so `p60 = p30 + (1 - p30) * h`. `p60 >= p30` always holds.

Training: Adam, 12 epochs, 1500 synthetic rows per training run from the `train`
regime. Scoring on `strong_wind`, `very_dry` and `steep` with a different seed.
Reference model: the same network with only the distance column.

Metrics: ROC-AUC, PR-AUC, Brier, log loss, reliability (expected calibration
error), precision, recall and F1, per horizon, with percentile bootstrap
intervals over held-out cells and a paired comparison against the reference.

## 3. Dispatch and containment planning

Crews come from `data/raw/core_reference/resources.csv`: six units with base,
hub, road speed, off-road speed, capacity, cooldown and refill time. Crew types
(hand, dozer, aerial) are assumed, because the sheet has none.

Objectives, in the order the planner applies them:

1. Cut where the expected 60-minute spread probability and WUI density are high.
2. Prefer cells that join a barrier, a road, or line already cut (anchoring).
3. Prefer short travel from the crew's current cell.
4. Never assign a cell twice.

Feasibility (`control/feasibility.py`): a full cycle is drive out, cut a full
load, refill, rest, drive back. The sustained rate is `capacity / cycle`. The
perimeter of a ring at Chebyshev radius `r` is `8r` cells. Arrival time is
`r / spread_rate`, where `spread_rate` is measured from the p90 flame distance.
The ring is feasible only when the arrival time beats the line time and the
budget covers the cells. A feasible ring is adopted once, after three steps. If
none is feasible the planner logs the reason and changes geometry.

Geometry when no ring is closable: a line behind the fire stops spread that has
already passed, so it cannot reduce the final area. The planner therefore gives
the crews only the ring cells within 50 degrees of the downwind direction, and
each crew takes a contiguous arc of that sector. This is an ablation, not a
tuning claim: on the same 30 seeds the full-ring arcs burned 830 ha (standard)
and 993 ha (stress); the head sector burns 740 ha and 891 ha. The sector is
re-planned when the ring grows or the wind turns by 30 degrees or more.

Predicted arrival time (`control/arrival.py`) is the median time to burn from
the 30-minute model: with a constant hazard, `lambda = -ln(1 - p30) / 3` and
`t50 = ln(2) / lambda`. `Planner.intercept` uses it to reject line the fire
would reach first. It was measured and it burned more area than the ring plan
(976 ha against 836 ha on 8 seeds), so it is not the default.

Containment means a closed line: the flood fill from the map edge cannot reach a
burning cell. Partial firebreaks are not counted.

## 4. BLACKOUT state estimation

- Packets carry `event_step` and `available_step`. Arrival is
  `max(supplied, event + 2 steps)`, so a delayed reading is never used early.
  Every feed accessor filters on `available_step <= now`.
- 384 ensemble members, each a map of the step at which every cell catches fire.
  Member spread speed is lognormal in 0.4 to 1.6.
- Likelihood: a 10-bin value histogram per class (unburned, burning, burned),
  fitted on CAL01 steps 18-42, tempered by 0.1 and scaled by the packet quality
  hint.
- Resampling: systematic, only when effective sample size drops below half.
  Resampling applies an 8% lognormal jitter to member speed.
- Forecast: each member continues six steps. `p30` and `p60` are the weighted
  share of members that newly affect the cell within 3 and 6 steps.
- Calibration: one logistic regression per model and horizon. P60 is clipped
  above P30.
- Models compared: ours (ensemble plus distance plus seen-hot), ensemble only,
  no-sensor ensemble, extrapolation, constant rate, persistence.
- Discipline: fit on CAL01 steps 18-42, score on steps 54 and 66. BLIND01/02 are
  predicted at their checkpoints and not scored, because no truth is supplied.

## 5. Ignition risk and protection order

The supplied `historical_transitions.csv` gives 12 120 edge samples with fuel,
moisture, slope, wind aligned to the target and distance, and the label "ignited
next step". A logistic fit on 70 percent of the scenario ids scores AUC 0.845 and
Brier 0.113 on the other 36 scenarios (base rate 0.197). The same coefficients
are applied to the static map, where wind enters as the downwind alignment, and
the result is blended with road/settlement access and a 5 x 5 blur of seen
detections:

    risk = 0.60 * model + 0.20 * access + 0.20 * prior

Barriers get zero. The score ranks where a spark is likely to catch. It does not
rank where an ongoing fire will spread: against held-out detections in unseen
8 x 8 blocks it scores AUC 0.445, so `RESULTS.md` and the dashboard report that
limit next to the model's 0.845.

Protection order for dispatch: homes 1.0, tea estates 0.6. Ridges carry no
priority value, because a ridge is a cheap place to anchor line, not an asset.
The planner adds a 1.5 anchor bonus for line that touches a barrier, a road, an
existing line or a ridge. Every strategy uses the same priority map.

## 6. Benchmark protocol

- 30 seeds, `range(42, 72)`, identical for every strategy.
- Same terrain, ignition and weather shift per seed.
- Strategies: none, naive (cut next to the nearest flame), ours.
- 24 crew-hour budget, 36 steps, `BENCH_STEPS`.
- Statistics: mean, median, p10, p90, seed-level 95% bootstrap interval of the
  mean, paired difference with bootstrap interval, paired sign-flip p-value,
  Cohen's dz, and the count of seeds where ours is better.
- Containment boundary: `make boundary` changes `base_rate` only, 10 seeds per
  rate, and counts a run as held only when a built line holds it.

## 7. Reproduce

    make data train bench boundary blackout results eval

All targets are offline. `make check` runs the tests and a CLI smoke run.
