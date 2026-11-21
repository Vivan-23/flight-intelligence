"""The batched realtime update must reproduce the single-flight update exactly.

Runs the notebook's real guidance/realtime code with deterministic stand-in
models (no GPU, data or TabPFN token needed).
"""
import ast
import contextlib
import io
import json
import math
import time
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
import torch

ROOT = Path(__file__).resolve().parents[3]
NOTEBOOK = ROOT / "notebooks/trajectory_generation_v5_realtime_live.ipynb"
# Cells holding pure definitions the realtime path depends on.
FULL_CELLS_MARKERS = [
    "MODEL FEATURES", "PHYSICAL CONSTANTS", "GEOMETRY", "PHASE + PROFILE",
    "DESTINATION TURN CONTROLLER", "V5 HYBRID GUIDANCE", "HARD CONSTRAINTS",
    "DETERMINISTIC POSITION INTEGRATION", "GRU + GUIDANCE + CONSTRAINTS",
    "V5 MULTIMODEL CONFIGURATION", "MULTIMODEL CONTROL PREDICTION",
    "MULTIMODEL-GUIDED NEXT STATE", "FULL REAL-TIME / MULTI-FLIGHT GENERATOR",
]
FUNCTIONS_ONLY_MARKERS = ["BUILD SUPERVISED TABULAR CONTROL DATA"]


class StubGRU(torch.nn.Module):
    """Deterministic, input-dependent prediction of the next normalized state."""
    def forward(self, x):
        last = x[:, -1, :]
        trend = x[:, -1, :] - x[:, -2, :]
        return last + 0.5 * trend + 0.01 * torch.tanh(x.mean(dim=1))


class StubRegressor:
    def __init__(self, column, scale):
        self.column, self.scale = column, scale
        self.calls = 0

    def predict(self, x):
        self.calls += 1
        x = np.asarray(x, dtype=np.float64)
        return self.scale * np.tanh(x[:, self.column] / (1 + abs(self.scale))) + 0.1 * x[:, 9] / 1000


def _exec_cells(nb, ns):
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        source = "".join(cell["source"])
        header = source[:400]
        if any(m in header for m in FUNCTIONS_ONLY_MARKERS):
            tree = ast.parse(source)
            nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
            exec(compile(ast.Module(body=nodes, type_ignores=[]), "nb", "exec"), ns)
        elif any(m in header for m in FULL_CELLS_MARKERS):
            exec(compile(source, "nb", "exec"), ns)
        if "def run_realtime_multiflight" in source:
            break


def load_namespace():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    ns = {"np": np, "pd": pd, "torch": torch, "time": time, "math": math, "WINDOW": 30}
    with contextlib.redirect_stdout(io.StringIO()):
        _exec_cells(nb, ns)
    ns.update(
        MEAN=np.zeros(9, dtype=np.float32), STD=np.ones(9, dtype=np.float32),
        DEVICE=torch.device("cpu"), model=StubGRU().eval(),
        hgb_models={"vertical_rate_fpm": StubRegressor(4, 900.0),
                    "acceleration_kt_per_sec": StubRegressor(5, 0.03),
                    "turn_rate_deg_per_sec": StubRegressor(6, 0.4)},
        tabpfn_models={"vertical_rate_fpm": StubRegressor(2, 700.0),
                       "acceleration_kt_per_sec": StubRegressor(3, 0.02),
                       "turn_rate_deg_per_sec": StubRegressor(10, 0.3)},
    )
    return ns


def seed(flight_id, lat, lon, hdg, start):
    rows = []
    for i in range(30):
        t = math.radians(hdg)
        rows.append({
            "trajectory_id": flight_id,
            "timestamp_utc": start + pd.Timedelta(seconds=10 * i),
            "latitude": lat + 0.004 * i * math.cos(t), "longitude": lon + 0.004 * i * math.sin(t),
            "altitude_ft": 500 + 150 * i, "ground_speed_kt": 160 + i,
            "vertical_rate_fpm": 900.0, "acceleration_kt_per_sec": 0.05,
            "turn_rate_deg_per_sec": 0.0, "track_sin": math.sin(t), "track_cos": math.cos(t),
        })
    return pd.DataFrame(rows)


class TestBatchEquivalence(unittest.TestCase):
    def test_batch_matches_single_flight_updates(self):
        ns = load_namespace()
        start = pd.Timestamp("2026-12-14T05:30:00Z")
        flights = [("A", 28.56, 77.10, 210, 19.09, 72.87), ("B", 19.09, 72.87, 30, 28.56, 77.10),
                   ("C", 12.95, 77.67, 90, 13.0, 80.17), ("D", 13.0, 80.17, 270, 12.95, 77.67)]
        def build():
            return {f: ns["RealTimeFlightState"](f, seed(f, la, lo, h, start), dla, dlo)
                    for f, la, lo, h, dla, dlo in flights}
        single, batch = build(), build()
        interval = 7  # force several TabPFN refreshes, staggered per flight
        for k, state in enumerate(batch.values()):
            state.tabpfn_cache["last_step"] = k - interval
            single[state.flight_id].tabpfn_cache["last_step"] = k - interval
            state.tabpfn_cache["prediction"] = {t: 0.0 for t in ns["CONTROL_TARGETS"]}
            single[state.flight_id].tabpfn_cache["prediction"] = {t: 0.0 for t in ns["CONTROL_TARGETS"]}

        for _ in range(400):
            expected = {f: ns["realtime_update_flight"](s, tabpfn_interval=interval, step_seconds=10)[0]
                        for f, s in single.items()}
            got, timing = ns["realtime_update_flights_batch"](
                list(batch.values()), tabpfn_interval=interval, step_seconds=10)
            for f in single:
                a, b = single[f], batch[f]
                self.assertEqual(a.reached, b.reached, f)
                self.assertEqual(a.step, b.step, f)
                np.testing.assert_allclose(a.window, b.window, rtol=1e-6, atol=1e-6, err_msg=f)
                self.assertEqual(a.tabpfn_cache["last_step"], b.tabpfn_cache["last_step"], f)
                if expected[f] is not None:
                    self.assertEqual(expected[f]["timestamp_utc"], got[f]["timestamp_utc"])
                    self.assertEqual(expected[f]["phase"], got[f]["phase"])
        self.assertGreater(timing["gru_seconds"], 0.0)

    def test_batch_uses_one_model_call_per_tick(self):
        ns = load_namespace()
        start = pd.Timestamp("2026-12-14T05:30:00Z")
        states = [ns["RealTimeFlightState"](f"F{i}", seed(f"F{i}", 20 + i, 75, 0, start), 25, 80)
                  for i in range(20)]
        calls = {"gru": 0}
        original = ns["model"].forward
        def counting(x):
            calls["gru"] += 1
            return original(x)
        ns["model"].forward = counting
        hgb = ns["hgb_models"]["vertical_rate_fpm"]
        before = hgb.calls
        ns["realtime_update_flights_batch"](states, tabpfn_interval=1000, step_seconds=10)
        self.assertEqual(calls["gru"], 1)
        self.assertEqual(hgb.calls - before, 1)


if __name__ == "__main__":
    unittest.main()
