"""Fly complete live (10 s) flights with the real V5 models and measure smoothness.

Compares the learned-residual ensemble against guidance alone (residuals off).
Usage: python scripts/smoothness_check.py [tabpfn_interval]
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "notebooks/v6_simulation"))
import run_v6  # noqa: E402
from v5_seed_builder import make_v5_seed  # noqa: E402
from v6_simulation.config import AIRPORTS  # noqa: E402

ROUTES = [("VIDP", "VABB"), ("VABB", "VIDP"), ("VOBL", "VOMM"), ("VECC", "VIDP"),
          ("VIDP", "OMDB"), ("VOMM", "VECC"), ("VAAH", "VABB"), ("VIDP", "VOBL")]
TABPFN_INTERVAL = int(sys.argv[1]) if len(sys.argv) > 1 else 1200


def metrics(df):
    turn = df.turn_rate_deg_per_sec.to_numpy()
    vr = df.vertical_rate_fpm.to_numpy()
    acc = df.acceleration_kt_per_sec.to_numpy()
    alt = df.altitude_ft.to_numpy()
    def flips(x, eps):
        s = np.sign(np.where(np.abs(x) > eps, x, 0))
        s = s[s != 0]
        return int(np.sum(s[1:] != s[:-1]))
    return {
        "steps": len(df),
        "max_d_turn_deg_s": float(np.max(np.abs(np.diff(turn)))),
        "p95_d_turn_deg_s": float(np.percentile(np.abs(np.diff(turn)), 95)),
        "turn_sign_flips": flips(turn, 0.05),
        "max_d_vrate_fpm": float(np.max(np.abs(np.diff(vr)))),
        "p95_d_vrate_fpm": float(np.percentile(np.abs(np.diff(vr)), 95)),
        "vrate_sign_flips": flips(vr, 100),
        "max_d_accel": float(np.max(np.abs(np.diff(acc)))),
        "accel_sign_flips": flips(acc, 0.005),
        "max_alt_jerk_ft": float(np.max(np.abs(np.diff(alt, 2)))) if len(alt) > 2 else 0.0,
    }


def fly(ns, origin, dest, residuals_on):
    ns["LEARNED_RESIDUAL_GAIN"] = 0.5 if residuals_on else 0.0
    flight = {"origin_icao": origin, "destination_icao": dest, "flight_id": f"{origin}-{dest}",
              "actual_departure": "2026-12-14T05:30:00Z"}
    seed = make_v5_seed(flight, seed=7)
    a = AIRPORTS[dest]
    state = ns["RealTimeFlightState"](flight["flight_id"], seed, a.lat, a.lon)
    feats = ns["build_current_tabular_features"](state.window[-1], a.lat, a.lon)
    state.tabpfn_cache["prediction"] = {t: float(ns["hgb_models"][t].predict(feats)[0]) for t in ns["CONTROL_TARGETS"]}
    state.tabpfn_cache["last_step"] = 30 - TABPFN_INTERVAL  # first genuine refresh after 30 steps
    rows = []
    for _ in range(4000):
        out, _ = ns["realtime_update_flight"](state, tabpfn_interval=TABPFN_INTERVAL, step_seconds=10)
        if state.reached:
            break
        rows.append(out)
    df = pd.DataFrame(rows)
    return df, state.reached


def main():
    _, ns = run_v6.load_v5_generator(
        ROOT / "notebooks/trajectory_generation_v5_realtime_live.ipynb", include_realtime=True)
    report = []
    out_dir = ROOT / "outputs" / "smoothness"
    out_dir.mkdir(parents=True, exist_ok=True)
    for origin, dest in ROUTES:
        for on in (True, False):
            df, reached = fly(ns, origin, dest, on)
            df.to_csv(out_dir / f"{origin}-{dest}-{'model' if on else 'guidance'}.csv", index=False)
            m = metrics(df)
            m.update(route=f"{origin}-{dest}", mode="model" if on else "guidance", reached=bool(reached))
            report.append(m)
            print(json.dumps(m), flush=True)
    pd.DataFrame(report).to_csv(out_dir / "report.csv", index=False)


if __name__ == "__main__":
    main()
