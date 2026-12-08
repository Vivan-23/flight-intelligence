"""Audit the current notebook and data without training or changing models."""

from __future__ import annotations

import ast
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np
import pyarrow.parquet as pq


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/trajectory_generation_v5_realtime_live.ipynb"


GUIDANCE_FUNCTIONS = {
    "haversine_km", "distance_to_destination", "bearing_to_destination",
    "wrap_angle", "initial_bearing", "destination_point", "get_flight_phase",
    "target_speed_for_phase", "target_altitude_for_distance",
    "destination_turn_controller", "blend_learned_control",
    "apply_phase_guidance", "constrain_state", "advance_position",
    "gru_stride", "gru_history_rows", "gru_input_window",
    "rate_limited_lag", "planned_speed_limit", "_profile_altitude_for_distance",
}
GUIDANCE_CONSTANTS = {"VRATE_PHASE_LIMITS", "WINDOW"}


def load_guidance_namespace(notebook):
    """Execute only the notebook's pure guidance/physics definitions."""
    namespace = {"np": np}
    for cell in notebook["cells"]:
        source = "".join(cell.get("source", []))
        if cell["cell_type"] != "code":
            continue
        tree = ast.parse(source)
        nodes = [node for node in tree.body
                 if isinstance(node, ast.FunctionDef) and node.name in GUIDANCE_FUNCTIONS]
        nodes += [node for node in tree.body if isinstance(node, ast.Assign)
                  and any(getattr(t, "id", None) in GUIDANCE_CONSTANTS for t in node.targets)]
        if "EARTH_RADIUS_KM = 6371.0088" in source:
            nodes = [node for node in tree.body if isinstance(node, ast.Assign)]
        if nodes:
            exec(compile(ast.Module(body=nodes, type_ignores=[]), str(NOTEBOOK), "exec"), namespace)
    return namespace


def next_state(namespace, previous, prediction, dt=10.0):
    guided, phase = namespace["apply_phase_guidance"](
        previous, prediction, 19.0896, 72.8656, dt)
    constrained = namespace["constrain_state"](previous, guided, dt)
    return namespace["advance_position"](previous, constrained, dt), phase


AUDIT_STATES = [
    (28.0, 77.0, 30000.0, 400.0),   # enroute
    (19.5, 73.0, 12000.0, 280.0),   # descent/terminal
    (19.1, 72.9, 2000.0, 150.0),    # arrival
]


def audit_guidance(notebook):
    namespace = load_guidance_namespace(notebook)
    results = []
    for latitude, longitude, altitude, speed in AUDIT_STATES:
        previous = np.array([latitude, longitude, altitude, speed, 0., 0., 0., 0., 1.])
        extreme = [next_state(namespace, previous, p)[0]
                   for p in (np.zeros(9), np.full(9, 9999.))]
        # Realistic learned controls: a modest climb, acceleration and turn.
        plausible = previous.copy(); plausible[4:7] = [800.0, 0.03, 0.4]
        baseline = previous.copy()
        _, phase = next_state(namespace, previous, baseline)
        results.append({
            "phase": phase,
            "max_state_difference": float(np.max(np.abs(extreme[0] - extreme[1]))),
            "plausible_control_difference": float(np.max(np.abs(
                next_state(namespace, previous, plausible)[0]
                - next_state(namespace, previous, baseline)[0]))),
        })
    return results


def audit_splits():
    identifiers = {}
    results = {}
    for split in ["train", "validation", "test"]:
        path = ROOT / "data/gold/synthetic" / f"{split}.parquet"
        ids = set()
        intervals, sources = Counter(), Counter()
        rows = 0
        for batch in pq.ParquetFile(path).iter_batches(
            batch_size=100000,
            columns=["trajectory_id", "delta_time_seconds", "source_type"],
        ):
            columns = batch.to_pydict()
            ids.update(columns["trajectory_id"])
            intervals.update(columns["delta_time_seconds"])
            sources.update(columns["source_type"])
            rows += batch.num_rows
        identifiers[split] = ids
        results[split] = {"rows": rows, "trajectories": len(ids),
                          "interval_seconds": dict(intervals), "sources": dict(sources)}
    results["trajectory_overlap"] = {
        f"{left}/{right}": len(identifiers[left] & identifiers[right])
        for left, right in [("train", "validation"), ("train", "test"), ("validation", "test")]
    }
    return results


def audit_seed():
    sys.path.insert(0, str(ROOT / "notebooks/v6_simulation"))
    from v5_seed_builder import make_v5_seed

    flight = {"origin_icao": "VIDP", "destination_icao": "VABB",
              "actual_departure": "2026-11-20T00:00:00Z", "flight_id": "audit"}
    seed = make_v5_seed(flight, seed=42)
    dt = seed.timestamp_utc.diff().dt.total_seconds()
    integrated_vrate = (seed.vertical_rate_fpm + seed.vertical_rate_fpm.shift()) / 2
    return {
        "rows": len(seed),
        "interval_seconds": dt.dropna().unique().tolist(),
        "repeatable": seed.equals(make_v5_seed(flight, seed=42)),
        "max_vertical_integration_error_ft": float((seed.altitude_ft.diff() - integrated_vrate * dt / 60).abs().max()),
        "max_acceleration_error_kt_per_sec": float((seed.ground_speed_kt.diff() / dt - seed.acceleration_kt_per_sec).abs().max()),
        "final_altitude_ft": float(seed.altitude_ft.iloc[-1]),
    }


if __name__ == "__main__":
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    result = {"guidance_model_sensitivity": audit_guidance(notebook),
              "seed": audit_seed(), "splits": audit_splits()}
    print(json.dumps(result, indent=2))
