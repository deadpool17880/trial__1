"""Cross-check proto/pyro-break CA against fireline/physics invariants."""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTO = ROOT.parents[1] / "proto" / "pyro-break"
sys.path.insert(0, str(PROTO))
sys.path.insert(0, str(ROOT))

import numpy as np

# pyro-break
import sim as pyro_sim

# fireline
from fireline.physics.spread import wind_factor, slope_factor, Weather, SpreadConfig
from fireline.physics.terrain import Terrain
from fireline.physics.config import CELL_M

report = {"pyro_break": {}, "fireline": {}, "cross": {}}

# --- pyro-break determinism ---
g = pyro_sim.load_or_make_grid(str(PROTO / "grid.npz"), seed=42)
r1 = pyro_sim.run_simulation(g, strategy="pyro_break", steps=12, seed=42)
r2 = pyro_sim.run_simulation(g, strategy="pyro_break", steps=12, seed=42)
burned1 = int((r1["state"] == 2).sum()) if "state" in r1 else None
burned2 = int((r2["state"] == 2).sum()) if "state" in r2 else None
report["pyro_break"]["deterministic_same_seed"] = (burned1 == burned2)
report["pyro_break"]["burned_cells_seed42"] = burned1

# barrier non-burnability
state = r1.get("state")
barrier = g["barrier_mask"]
if state is not None:
    report["pyro_break"]["barrier_cells_burned"] = int(((state == 1) | (state == 2))[barrier > 0.5].sum())

# wind alignment: downwind prob > upwind prob
H, W = g["elevation"].shape
# find a non-barrier cell
rr, cc = 20, 20
# set wind east
g2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in g.items()}
g2["wind_u"] = np.full((H, W), 5.0)
g2["wind_v"] = np.zeros((H, W))
moist = g2["moisture"] if "moisture" in g2 else np.full((H, W), 0.1)
p_down = pyro_sim._spread_prob(g2, g2["wind_u"], g2["wind_v"], moist, rr, cc, rr, cc + 1, math.sqrt(2))
p_up = pyro_sim._spread_prob(g2, g2["wind_u"], g2["wind_v"], moist, rr, cc, rr, cc - 1, math.sqrt(2))
report["pyro_break"]["wind_downwind_prob"] = float(p_down)
report["pyro_break"]["wind_upwind_prob"] = float(p_up)
report["pyro_break"]["wind_alignment_ok"] = bool(p_down > p_up)

# slope: uphill prob > flat
g3 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in g.items()}
# make neighbor higher
base_elev = g3["elevation"].copy()
g3["elevation"] = base_elev
# uphill neighbor (rr+1, cc) higher
g3["elevation"][rr + 1, cc] = base_elev[rr, cc] + 50.0
p_uphill = pyro_sim._spread_prob(g3, np.zeros((H, W)), np.zeros((H, W)), moist, rr, cc, rr + 1, cc, 1.0)
p_flat = pyro_sim._spread_prob(g3, np.zeros((H, W)), np.zeros((H, W)), moist, rr, cc, rr, cc + 1, 1.0)
# flat neighbor same elevation
g3["elevation"][rr, cc + 1] = base_elev[rr, cc]
p_flat = pyro_sim._spread_prob(g3, np.zeros((H, W)), np.zeros((H, W)), moist, rr, cc, rr, cc + 1, 1.0)
report["pyro_break"]["slope_uphill_prob"] = float(p_uphill)
report["pyro_break"]["slope_flat_prob"] = float(p_flat)
report["pyro_break"]["slope_gradient_ok"] = bool(p_uphill > p_flat)

# --- fireline physics ---
w = Weather(8.0, 270.0, 30.0)
cfg = SpreadConfig()
# downwind (east) factor > upwind (west): d_col +1 vs -1
f_down = wind_factor(w, 0, 1, cfg)
f_up = wind_factor(w, 0, -1, cfg)
report["fireline"]["wind_downwind_factor"] = float(f_down)
report["fireline"]["wind_upwind_factor"] = float(f_up)
report["fireline"]["wind_alignment_ok"] = bool(f_down > f_up)

# slope factor
sf_up = float(slope_factor(np.array([[50.0]]), CELL_M, cfg)[0, 0])
sf_flat = float(slope_factor(np.array([[0.0]]), CELL_M, cfg)[0, 0])
report["fireline"]["slope_uphill_factor"] = sf_up
report["fireline"]["slope_flat_factor"] = sf_flat
report["fireline"]["slope_gradient_ok"] = bool(sf_up > sf_flat)

out = ROOT / "artifacts" / "ca_crosscheck.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
