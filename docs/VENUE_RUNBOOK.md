# Venue Runbook - The Summit Expedition, Ooty

## Offline Doc Bundle
- Carry this repo zip on USB: `fireline_ooty_hacks_2026.zip`.
- Pre-download wheels if possible; otherwise use installed Python + pip cache.
- Copy `data/` and `artifacts/` folders to two devices.

## Power and Extension Cords
- Check extension cords and power strips before 5:00 AM drop.
- Label each cord; keep one spare per station.
- Charge laptops and phones to 100% the night before.
- Bring a power bank for the phone hotspot.

## Cold-Weather Precautions (5:00 AM Ooty)
- Temperature can drop near 5 C. Keep laptops in insulated bags.
- Warm batteries before use; cold batteries drain faster.
- Use fingerless gloves for typing; keep a hot drink.
- Condensation: let devices warm up before opening lids.

## 60-Second Fallback Demo Script (if live feeds drop)
1. Open the local dashboard: `python -m fireline.api.server --seed 42`.
2. Show Overview tab KPIs (burned area 769 ha vs 965 ha naive).
3. Switch to Model tab; show ignition risk table.
4. Run `python scripts/firms_ingest.py` to show offline FIRMS fixture fallback.
5. Show `artifacts/ca_crosscheck.json` for CA invariant checks.
6. Close with RESULTS.md headline numbers.

## Offline Smoke Tests
- `PYTHONPATH=. pytest -q` (see VERIFICATION.md for the last result)
- `PYTHONPATH=. python scripts/firms_ingest.py` (source=fixture)
- `PYTHONPATH=. python scripts/ca_crosscheck.py`
- `PYTHONPATH=. python -m bonus.mission02.weights` (if added)
