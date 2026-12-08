"""Hard-gate audit for synthetic aircraft trajectory datasets."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


SYNTHETIC_DIR = Path("data/gold/synthetic")
REAL_DIR = Path("data/gold")
AUDIT_DIR = SYNTHETIC_DIR / "audit"
EARTH_RADIUS_KM = 6371.0088
KM_PER_NM = 1.852

REQUIRED_POINT_COLUMNS = {
    "trajectory_id",
    "timestamp_utc",
    "latitude",
    "longitude",
    "altitude_ft",
    "ground_speed_kt",
    "track_deg",
    "vertical_speed_fpm",
    "phase",
    "origin_icao",
    "destination_icao",
    "distance_to_destination_km",
    "delta_time_seconds",
    "horizontal_distance_km",
    "horizontal_speed_kt",
    "acceleration_kt_per_sec",
    "turn_rate_deg_per_sec",
    "trajectory_status",
    "split",
    "source_type",
}

REQUIRED_METADATA_COLUMNS = {
    "trajectory_id",
    "aircraft_id",
    "aircraft_type",
    "origin_icao",
    "destination_icao",
    "great_circle_distance_km",
    "path_distance_km",
    "detour_ratio",
    "max_range_km",
    "trajectory_status",
    "split",
}

PHASE_ORDER = ["departure", "climb", "cruise", "descent", "approach", "arrival"]
ACCEL_LIMITS = {"departure": 0.16, "climb": 0.13, "cruise": 0.04, "descent": 0.12, "approach": 0.12, "arrival": 25.0}


def haversine_km(lat1: Any, lon1: Any, lat2: Any, lon2: Any) -> Any:
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return EARTH_RADIUS_KM * 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def bearing_deg(lat1: Any, lon1: Any, lat2: Any, lon2: Any) -> Any:
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    y = np.sin(lon2 - lon1) * np.cos(lat2)
    x = np.cos(lat1) * np.sin(lat2) - np.sin(lat1) * np.cos(lat2) * np.cos(lon2 - lon1)
    return (np.degrees(np.arctan2(y, x)) + 360) % 360


def angular_delta_deg(new: Any, old: Any) -> Any:
    return ((new - old + 180) % 360) - 180


def describe(series: pd.Series) -> dict[str, float | int | None]:
    s = pd.to_numeric(series, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
    if s.empty:
        return {"count": 0}
    return {
        "count": int(len(s)),
        "mean": float(s.mean()),
        "median": float(s.median()),
        "std": float(s.std(ddof=0)),
        "p01": float(s.quantile(0.01)),
        "p05": float(s.quantile(0.05)),
        "p95": float(s.quantile(0.95)),
        "p99": float(s.quantile(0.99)),
        "min": float(s.min()),
        "max": float(s.max()),
    }


def issue(level: str, category: str, code: str, trajectory_id: str, details: dict[str, Any]) -> dict[str, Any]:
    return {"level": level, "category": category, "code": code, "trajectory_id": trajectory_id, "details": json.dumps(details, default=str)}


def load_inputs(synthetic_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    points_path = synthetic_dir / "trajectory_points.parquet"
    meta_path = synthetic_dir / "trajectory_metadata.parquet"
    rejected_path = synthetic_dir / "rejected_trajectories.parquet"
    if not points_path.exists():
        points_path = synthetic_dir / "synthetic_trajectory_points.parquet"
    if not meta_path.exists():
        meta_path = synthetic_dir / "synthetic_trajectory_metadata.parquet"
    if not rejected_path.exists():
        rejected_path = synthetic_dir / "rejected_synthetic_trajectories.parquet"
    rejected = pd.read_parquet(rejected_path) if rejected_path.exists() else pd.DataFrame()
    return pd.read_parquet(points_path), pd.read_parquet(meta_path), rejected


def validate(points: pd.DataFrame, metadata: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    issues: list[dict[str, Any]] = []
    missing_points = REQUIRED_POINT_COLUMNS - set(points.columns)
    missing_meta = REQUIRED_METADATA_COLUMNS - set(metadata.columns)
    if missing_points:
        issues.append(issue("HARD_FAIL", "schema", "MISSING_POINT_COLUMNS", "*", {"missing": sorted(missing_points)}))
    if missing_meta:
        issues.append(issue("HARD_FAIL", "schema", "MISSING_METADATA_COLUMNS", "*", {"missing": sorted(missing_meta)}))
    if issues:
        return pd.DataFrame(issues), pd.DataFrame()

    numeric_cols = [c for c in REQUIRED_POINT_COLUMNS if c in points.columns and c not in {"trajectory_id", "timestamp_utc", "phase", "origin_icao", "destination_icao", "trajectory_status", "split", "source_type"}]
    if points[numeric_cols].replace([np.inf, -np.inf], np.nan).isna().any().any():
        issues.append(issue("HARD_FAIL", "schema", "NAN_OR_INF", "*", {}))
    if not (points["source_type"] == "synthetic").all():
        issues.append(issue("HARD_FAIL", "identity", "INVALID_SOURCE_TYPE", "*", {}))
    if metadata["trajectory_id"].duplicated().any():
        issues.append(issue("HARD_FAIL", "identity", "DUPLICATE_TRAJECTORY_METADATA", "*", {}))
    split_sets = [set(points.loc[points["split"] == s, "trajectory_id"]) for s in ["train", "validation", "test"]]
    if split_sets[0] & split_sets[1] or split_sets[0] & split_sets[2] or split_sets[1] & split_sets[2]:
        issues.append(issue("HARD_FAIL", "split", "TRAIN_VALIDATION_TEST_LEAKAGE", "*", {}))

    traj_rows: list[dict[str, Any]] = []
    meta_lookup = metadata.set_index("trajectory_id", drop=False)
    for tid, g in points.sort_values(["trajectory_id", "timestamp_utc"]).groupby("trajectory_id", sort=False):
        row: dict[str, Any] = {"trajectory_id": tid, "hard_failures": 0, "warnings": 0}
        m = meta_lookup.loc[tid] if tid in meta_lookup.index else None
        if m is None:
            issues.append(issue("HARD_FAIL", "identity", "MISSING_METADATA", tid, {}))
            continue
        dt = g["timestamp_utc"].diff().dt.total_seconds()
        moving = dt > 0
        if not moving.iloc[1:].all() or g["timestamp_utc"].duplicated().any():
            issues.append(issue("HARD_FAIL", "time", "TIMESTAMP_ORDER_OR_DUPLICATE", tid, {}))
        if not (g["latitude"].between(-90, 90).all() and g["longitude"].between(-180, 180).all()):
            issues.append(issue("HARD_FAIL", "geographic", "INVALID_COORDINATES", tid, {}))
        prev_lat, prev_lon = g["latitude"].shift(), g["longitude"].shift()
        distance = haversine_km(prev_lat, prev_lon, g["latitude"], g["longitude"]).fillna(0.0)
        implied_speed = np.where(moving, distance / (dt / 3600) / KM_PER_NM, 0.0)
        speed_error = pd.Series(np.where(moving & (g["ground_speed_kt"] > 30), np.abs(implied_speed - g["ground_speed_kt"]) / g["ground_speed_kt"], 0.0), index=g.index)
        hard_speed_bad = int((speed_error[moving] > 0.10).sum())
        normal_speed_bad = int((speed_error[moving] > 0.05).sum())
        if hard_speed_bad:
            issues.append(issue("HARD_FAIL", "horizontal_kinematics", "HORIZONTAL_KINEMATIC_INCONSISTENCY", tid, {"bad_points_gt_10pct": hard_speed_bad, "max_relative_error": float(speed_error.max())}))
        elif normal_speed_bad:
            issues.append(issue("WARNING", "horizontal_kinematics", "HORIZONTAL_KINEMATIC_WARNING", tid, {"bad_points_gt_5pct": normal_speed_bad, "max_relative_error": float(speed_error.max())}))
        vertical = np.where(moving, g["altitude_ft"].diff().fillna(0.0) / dt * 60, 0.0)
        vertical_error = np.abs(vertical - g["vertical_speed_fpm"])
        if float(np.nanmax(vertical_error)) > 1e-6:
            issues.append(issue("HARD_FAIL", "vertical_kinematics", "INVALID_VERTICAL_KINEMATICS", tid, {"max_abs_error_fpm": float(np.nanmax(vertical_error))}))
        track = bearing_deg(prev_lat, prev_lon, g["latitude"], g["longitude"])
        track_error = np.abs(angular_delta_deg(g["track_deg"], pd.Series(track, index=g.index).bfill()))
        if float(np.nanmax(track_error)) > 1e-4:
            issues.append(issue("HARD_FAIL", "turn_rate", "TRACK_NOT_DERIVED_FROM_MOVEMENT", tid, {"max_abs_error_deg": float(np.nanmax(track_error))}))
        current_limit = g["phase"].map(ACCEL_LIMITS).fillna(0.08)
        previous_limit = g["phase"].shift().map(ACCEL_LIMITS).fillna(current_limit)
        accel_limit = pd.concat([current_limit, previous_limit], axis=1).max(axis=1)
        accel_bad = int((g["acceleration_kt_per_sec"].abs() > accel_limit).sum())
        if accel_bad:
            issues.append(issue("HARD_FAIL", "acceleration", "EXCESSIVE_ACCELERATION", tid, {"bad_points": accel_bad}))
        if int((g["turn_rate_deg_per_sec"].abs() > 3.0).sum()):
            issues.append(issue("HARD_FAIL", "turn_rate", "EXCESSIVE_TURN_RATE", tid, {"max_turn_rate": float(g["turn_rate_deg_per_sec"].abs().max())}))
        phase_rank = g["phase"].map({p: i for i, p in enumerate(PHASE_ORDER)})
        if phase_rank.isna().any() or (phase_rank.diff().fillna(0) < 0).any() or g["phase"].iloc[-1] != "arrival":
            issues.append(issue("HARD_FAIL", "phase", "INVALID_PHASE_SEQUENCE", tid, {"phases": list(g["phase"].drop_duplicates())}))
        if float(m["great_circle_distance_km"]) > float(m["max_range_km"]) * 0.85:
            issues.append(issue("HARD_FAIL", "aircraft", "AIRCRAFT_RANGE_EXCEEDED", tid, {"route_km": float(m["great_circle_distance_km"]), "max_range_km": float(m["max_range_km"])}))
        if float(m["detour_ratio"]) < 1.0:
            issues.append(issue("HARD_FAIL", "distance", "DETOUR_RATIO_LT_ONE", tid, {"detour_ratio": float(m["detour_ratio"])}))
        arrival_distance = float(g["distance_to_destination_km"].iloc[-1])
        arrival_alt_delta = abs(float(g["altitude_ft"].iloc[-1]) - float(m.get("destination_elevation_ft", g["altitude_ft"].iloc[-1])))
        if g["trajectory_status"].iloc[-1] != "completed" or arrival_distance > 2.0 or arrival_alt_delta > 900:
            issues.append(issue("HARD_FAIL", "route_completion", "DESTINATION_NOT_REACHED", tid, {"arrival_distance_km": arrival_distance, "arrival_altitude_delta_ft": arrival_alt_delta}))
        ttd_bad = int(((g["distance_to_destination_km"].diff().fillna(0) > 5) & (g["phase"] != "departure")).sum())
        if ttd_bad:
            issues.append(issue("WARNING", "time_to_destination", "DISTANCE_TO_DESTINATION_INCREASE", tid, {"bad_points": ttd_bad}))
        row.update({
            "point_count": int(len(g)),
            "duration_seconds": float(g["elapsed_time_sec"].max() if "elapsed_time_sec" in g else g["elapsed_time_seconds"].max()),
            "path_distance_km": float(distance.sum()),
            "great_circle_distance_km": float(m["great_circle_distance_km"]),
            "detour_ratio": float(distance.sum() / float(m["great_circle_distance_km"])),
            "max_horizontal_speed_relative_error": float(speed_error.max()),
            "horizontal_points_within_5pct": float((speed_error[moving] <= 0.05).mean() if moving.any() else 1.0),
            "vertical_max_abs_error_fpm": float(np.nanmax(vertical_error)),
            "max_acceleration_kt_per_sec": float(g["acceleration_kt_per_sec"].abs().max()),
            "max_turn_rate_deg_per_sec": float(g["turn_rate_deg_per_sec"].abs().max()),
            "arrival_distance_km": arrival_distance,
            "aircraft_range_ok": bool(float(m["great_circle_distance_km"]) <= float(m["max_range_km"]) * 0.85),
            "phase_order_ok": bool(not phase_rank.isna().any() and not (phase_rank.diff().fillna(0) < 0).any() and g["phase"].iloc[-1] == "arrival"),
        })
        traj_rows.append(row)

    issues_df = pd.DataFrame(issues, columns=["level", "category", "code", "trajectory_id", "details"])
    trajectory_df = pd.DataFrame(traj_rows)
    if not issues_df.empty:
        counts = issues_df.groupby("trajectory_id")["level"].value_counts().unstack(fill_value=0)
        trajectory_df = trajectory_df.merge(counts, left_on="trajectory_id", right_index=True, how="left")
        if "HARD_FAIL" not in trajectory_df:
            trajectory_df["HARD_FAIL"] = 0
        if "WARNING" not in trajectory_df:
            trajectory_df["WARNING"] = 0
        trajectory_df["hard_failures"] = trajectory_df["HARD_FAIL"].fillna(0).astype(int)
        trajectory_df["warnings"] = trajectory_df["WARNING"].fillna(0).astype(int)
    return issues_df, trajectory_df


def write_plots(points: pd.DataFrame, trajectory_summary: pd.DataFrame, audit_dir: Path, seed: int) -> None:
    try:
        import matplotlib.pyplot as plt
    except Exception:
        return
    plot_dir = audit_dir / "plots"
    if plot_dir.exists():
        for p in plot_dir.glob("*.png"):
            p.unlink()
    plot_dir.mkdir(parents=True, exist_ok=True)
    sample_ids = set(trajectory_summary.sample(min(4, len(trajectory_summary)), random_state=seed)["trajectory_id"])
    for col in ["duration_seconds", "great_circle_distance_km", "max_acceleration_kt_per_sec", "max_turn_rate_deg_per_sec"]:
        if col in trajectory_summary:
            sample_ids.add(str(trajectory_summary.sort_values(col).iloc[0]["trajectory_id"]))
            sample_ids.add(str(trajectory_summary.sort_values(col).iloc[-1]["trajectory_id"]))
    for tid in sorted(sample_ids):
        g = points[points["trajectory_id"] == tid].sort_values("timestamp_utc")
        if g.empty:
            continue
        x = g["elapsed_time_sec"] / 60
        for col, ylabel in [
            ("altitude_ft", "Altitude ft"),
            ("ground_speed_kt", "Ground speed kt"),
            ("vertical_speed_fpm", "Vertical speed fpm"),
            ("distance_to_destination_km", "Distance to destination km"),
            ("acceleration_kt_per_sec", "Acceleration kt/s"),
            ("turn_rate_deg_per_sec", "Turn rate deg/s"),
        ]:
            plt.figure(figsize=(7, 3.5))
            plt.plot(x, g[col])
            plt.xlabel("Elapsed minutes")
            plt.ylabel(ylabel)
            plt.title(f"{tid} {col}")
            plt.tight_layout()
            plt.savefig(plot_dir / f"{tid}_{col}.png")
            plt.close()
        plt.figure(figsize=(5, 4))
        plt.plot(g["longitude"], g["latitude"], marker=".", linewidth=1)
        plt.xlabel("Longitude")
        plt.ylabel("Latitude")
        plt.title(f"{tid} route")
        plt.tight_layout()
        plt.savefig(plot_dir / f"{tid}_map.png")
        plt.close()


def compare_sparse_real(real_points: pd.DataFrame, synth_points: pd.DataFrame) -> pd.DataFrame:
    rows = []
    synth_10min = synth_points[synth_points["elapsed_time_sec"] % 600 == 0].copy()
    mapping = [
        ("altitude_ft", "altitude_ft", "altitude_ft"),
        ("ground_speed_kt", "ground_speed_kt", "ground_speed_kt"),
        ("vertical_speed_fpm", "vertical_speed_fpm", "vertical_speed_fpm"),
    ]
    for name, real_col, synth_col in mapping:
        if real_col not in real_points or synth_col not in synth_10min:
            continue
        rows.append({"metric": name, "real_sparse": describe(real_points[real_col]), "synthetic_downsampled_10min": describe(synth_10min[synth_col])})
    return pd.DataFrame(rows)


def audit(args: argparse.Namespace) -> dict[str, Any]:
    points, metadata, rejected = load_inputs(Path(args.synthetic_dir))
    real_points = pd.read_parquet(Path(args.real_dir) / "trajectory_points.parquet")
    audit_dir = Path(args.audit_dir)
    audit_dir.mkdir(parents=True, exist_ok=True)
    issues, traj = validate(points, metadata)
    issues.to_parquet(audit_dir / "validation_results.parquet", index=False)
    issues.to_csv(audit_dir / "validation_results.csv", index=False)
    traj.to_parquet(audit_dir / "trajectory_summary.parquet", index=False)
    traj.to_csv(audit_dir / "trajectory_summary.csv", index=False)
    compare_sparse_real(real_points, points).to_csv(audit_dir / "statistical_comparison.csv", index=False)
    route_summary = metadata.groupby("route", as_index=False).agg(trajectories=("trajectory_id", "count"), median_distance_km=("great_circle_distance_km", "median"))
    aircraft_summary = metadata.groupby(["aircraft_type", "aircraft_category"], as_index=False).agg(trajectories=("trajectory_id", "count"), median_range_km=("max_range_km", "median"))
    route_summary.to_csv(audit_dir / "route_summary.csv", index=False)
    aircraft_summary.to_csv(audit_dir / "aircraft_summary.csv", index=False)
    if not rejected.empty:
        rejected.groupby("rejection_reason", as_index=False).size().to_csv(audit_dir / "rejection_summary.csv", index=False)
    write_plots(points, traj, audit_dir, args.seed)

    hard = issues[issues["level"] == "HARD_FAIL"] if not issues.empty else pd.DataFrame()
    warnings = issues[issues["level"] == "WARNING"] if not issues.empty else pd.DataFrame()
    completed = (metadata["trajectory_status"] == "completed").mean()
    horizontal_point_pass = float((traj["horizontal_points_within_5pct"] >= 0.995).mean()) if not traj.empty else 0.0
    summary = {
        "final_verdict": "READY_FOR_ML_TRAINING" if hard.empty and horizontal_point_pass >= 0.995 and completed >= 0.99 else "NOT_READY_FOR_ML_TRAINING",
        "hard_failures": int(len(hard)),
        "warnings": int(len(warnings)),
        "trajectories": int(metadata["trajectory_id"].nunique()),
        "points": int(len(points)),
        "accepted_trajectories": int((metadata["trajectory_status"] == "completed").sum()),
        "rejected_trajectories": int(rejected["trajectory_id"].nunique()) if not rejected.empty and "trajectory_id" in rejected else 0,
        "horizontal_kinematic_consistency_5pct_trajectory_rate": horizontal_point_pass,
        "horizontal_max_relative_error": float(traj["max_horizontal_speed_relative_error"].max()) if not traj.empty else None,
        "vertical_kinematic_max_abs_error_fpm": float(traj["vertical_max_abs_error_fpm"].max()) if not traj.empty else None,
        "aircraft_range_valid_trajectory_rate": float(traj["aircraft_range_ok"].mean()) if not traj.empty else None,
        "phase_valid_trajectory_rate": float(traj["phase_order_ok"].mean()) if not traj.empty else None,
        "destination_completion_rate": float(completed),
        "split_trajectories": metadata["split"].value_counts().to_dict(),
        "split_points": points["split"].value_counts().to_dict(),
        "detour_ratio": describe(metadata["detour_ratio"]),
        "duration_seconds": describe(metadata["duration_seconds"]),
        "cruise_altitude_ft": describe(metadata["target_cruise_altitude_ft"]),
        "cruise_speed_kt": describe(metadata["target_cruise_speed_kt"]),
        "before_vs_after": {
            "horizontal_speed_consistency": {"before": "known failing: lat/lon and speed were independently generated", "after_max_relative_error": float(traj["max_horizontal_speed_relative_error"].max()) if not traj.empty else None},
            "heading_track": {"before": "heading_deg was set equal to track_deg", "after": "heading_deg omitted; track_deg is derived from movement"},
            "aircraft_range_violations": {"before": "aircraft selection not conditioned on range", "after_hard_failures": int((hard["code"] == "AIRCRAFT_RANGE_EXCEEDED").sum()) if not hard.empty else 0},
            "completed_flights": {"before": "max-duration truncation could be accepted", "after_completion_rate": float(completed)},
        },
        "known_limitations": [
            "Reference observations are sparse FIDS-derived data and are downsample comparison targets only.",
            "No wind model is implemented, so heading is intentionally omitted.",
            "Route corridors are stochastic waypoint corridors, not actual filed routes or ATC clearances.",
        ],
    }
    (audit_dir / "validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (SYNTHETIC_DIR / "validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (SYNTHETIC_DIR / "quality_report.html").write_text("<html><body><h1>Synthetic Trajectory Audit</h1><pre>" + json.dumps(summary, indent=2) + "</pre></body></html>", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if summary["final_verdict"] != "READY_FOR_ML_TRAINING":
        raise SystemExit(1)
    return summary


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--synthetic-dir", default=str(SYNTHETIC_DIR))
    p.add_argument("--real-dir", default=str(REAL_DIR))
    p.add_argument("--audit-dir", default=str(AUDIT_DIR))
    p.add_argument("--seed", type=int, default=42)
    return p.parse_args()


if __name__ == "__main__":
    audit(parse_args())
