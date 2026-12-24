Our map says how likely each cell is to burn, and we show its calibration and where it is weak.
It runs fully offline, and every benchmark figure on screen comes from the same file the command line writes.
Crews cost real travel: road speed on a road, off-road speed elsewhere, uphill extra, and a hub refill loop.
When flame visibility disappears, it keeps forecasting from delayed packets. On held-out CAL01 it beats persistence and extrapolation; the no-sensor prior still has the better log loss.
We measure what a 10-minute packet delay does to the first cells a commander defends, and we state it in one file: `artifacts/eval_summary.json`.

## Scope note
`bonus/mission02/` (audio/weights) is bonus material and is out of scope for the core submission. It is not required for `make check` or the benchmark.

## Synthetic boundary (read before judging)
Roads, WUI homes, crew specs, and blind sectors are synthetic or assumed. There are no native rasters, no DEM GeoTIFF, no ESA WorldCover raster, no OSM extract and no water layer. Fuel and spread are simulated; blind sectors use our engine plus CAL01 sensor noise. Nothing here is validated against a real fire. Treat simulation caveats as limits of the prototype, not as real-world findings.
