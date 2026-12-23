# Fireline

Wildfire spread, crew dispatch and blind-sector burn probabilities on a 64 × 64 grid (100 m cells, 10-minute steps). Runs offline after setup.

## Run
    make setup     # once, needs internet (or a local wheel cache); Python 3.11+
    make test
    make run       # open http://127.0.0.1:8000

## Reproduce
`make data`, `make train`, `make bench`, `make blackout`, `make band` (BLIND seed range), `make results`. All use `SEED=42` by default. `make bench` covers 6 hours; Blackout covers 12, matching the supplied checkpoints.

## Data provenance
| Layer | Source |
|---|---|
| Elevation, fuel density, moisture, cover, weather, packets, CAL01 truth | Supplied synthetic benchmark data |
| Roads, homes (WUI) | Synthetic, added by us |
| Water | Absent |
| Live fuel share | Assumed by land cover |
| Simulated blind sectors | Our engine plus CAL01 sensor noise |

The grid origin is cell C0000, row northward, column eastward (assumed). No real-world CRS is claimed. Details: `data/provenance.json`.

## Method
Spread is a Rothermel-inspired cellular automaton, not the Rothermel equations. Dispatch greedily picks the segment maximising (P60 + 3 × homes nearby) × anchor bonus / (travel + cut steps). The model is a small NumPy network. Blackout is a particle filter.

## Limitations
- Data is synthetic, so nothing here is validated against a real fire.
- Check RESULTS.md for containment and for the stress case, where we do not beat the naive plan.
- Dispatch is greedy, not a global optimiser. At seed 42 (standard), 6 of 16 orders defend homes at risk below 0.05, and none has an anchor.
- The model barely beats distance-only ranking on AUC; its gain is mainly Brier.
- The full-visibility band is wind sensitivity, not a confidence interval. The blind-sector band is the range over three filter seeds, also not a confidence interval.
- BLIND01/02 are unscored. Sensor assimilation does not always improve log loss.
