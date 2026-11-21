"""Fast closed-loop smoothness check of the notebook guidance (no ML models).

Learned controls are emulated as noisy/biased predictions so the effect of
model jitter is measured without loading GRU/HGB/TabPFN.
Usage: python scripts/guidance_smoothness_sim.py [notebook.ipynb]
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import audit_ml_architecture as audit  # noqa: E402

sys.path.insert(0, str(ROOT / "notebooks/v6_simulation"))
from v6_simulation.config import AIRPORTS  # noqa: E402

ROUTES = [("VIDP", "VABB"), ("VABB", "VIDP"), ("VOBL", "VOMM"), ("VECC", "VIDP"),
          ("VIDP", "OMDB"), ("VOMM", "VECC"), ("VAAH", "VABB"), ("VIDP", "VOBL")]


def fly(ns, origin, dest, mode, rng, dt=10.0):
    o, d = AIRPORTS[origin], AIRPORTS[dest]
    hdg = ns["bearing_to_destination"](o.lat, o.lon, d.lat, d.lon)
    s = np.array([o.lat, o.lon, 3000.0, 210.0, 1800.0, 0.04, 0.0,
                  np.sin(np.radians(hdg)), np.cos(np.radians(hdg))])
    rows = []
    for _ in range(8000):
        dist = ns["distance_to_destination"](s[0], s[1], d.lat, d.lon)
        if dist <= 2 and s[2] <= 1500 and 120 <= s[3] <= 180 and abs(s[4]) <= ns["ARRIVAL_VERTICAL_RATE_MAX_FPM"]:
            return np.array(rows), True
        p = s.copy()
        if mode == "noisy":       # unbiased model jitter around the current controls
            p[4:7] = s[4:7] + rng.normal(0, [600, 0.03, 0.4])
        elif mode == "biased":    # persistent wrong model
            p[4:7] = [1500, 0.08, 3.0]
        g, _ = ns["apply_phase_guidance"](s, p, d.lat, d.lon, dt)
        s = ns["advance_position"](s, ns["constrain_state"](s, g, dt), dt)
        rows.append(s.copy())
    return np.array(rows), False


def orbit_steps(ns, rows, dest):
    """Steps spent after first coming within 5 km of the destination."""
    d = [ns["distance_to_destination"](r[0], r[1], dest.lat, dest.lon) for r in rows]
    first = next((i for i, x in enumerate(d) if x <= 5.0), len(d))
    return len(d) - first


def summary(rows):
    dv, da, dtn = (np.abs(np.diff(rows[:, i])) for i in (4, 5, 6))
    turn = rows[:, 6]
    sgn = np.sign(np.where(np.abs(turn) > 0.05, turn, 0)); sgn = sgn[sgn != 0]
    return dict(steps=len(rows), max_dvrate=dv.max(), p95_dvrate=np.percentile(dv, 95),
                max_dturn=dtn.max(), p95_dturn=np.percentile(dtn, 95), max_daccel=da.max(),
                turn_flips=int(np.sum(sgn[1:] != sgn[:-1])), arrive_kt=rows[-1, 3])


def main():
    nb_path = Path(sys.argv[1]) if len(sys.argv) > 1 else audit.NOTEBOOK
    ns = audit.load_guidance_namespace(json.loads(nb_path.read_text(encoding="utf-8")))
    rng = np.random.default_rng(0)
    worst = {}
    for mode in ("guidance", "noisy", "biased"):
        ns["LEARNED_RESIDUAL_GAIN"] = 0.0 if mode == "guidance" else 0.5
        fails, agg = [], []
        for o, d in ROUTES:
            rows, ok = fly(ns, o, d, mode, rng)
            if not ok:
                fails.append(f"{o}-{d}")
            item = summary(rows)
            item["final_5km_steps"] = orbit_steps(ns, rows, AIRPORTS[d])
            agg.append(item)
        keys = agg[0].keys()
        worst[mode] = {k: round(float(max(a[k] for a in agg)), 4) for k in keys}
        worst[mode]["failed_routes"] = fails
    print(json.dumps(worst, indent=1))


if __name__ == "__main__":
    main()
