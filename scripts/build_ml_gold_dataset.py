"""Build an auditable ML-ready gold layer from observed trajectory points.

This script deliberately treats AeroDataBox airport-FIDS locations as sparse
observations, not complete flown routes.  It never interpolates observations.
Run from the repository root:

    python scripts/build_ml_gold_dataset.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUTS = [
    PROJECT_ROOT / "data" / "processed" / "trajectory_points_international.csv",
    PROJECT_ROOT / "data" / "processed" / "trajectory_points_indian.csv",
]
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "gold"
EARTH_RADIUS_KM = 6371.0088
POINT_COLUMNS = [
    "trajectory_id", "timestamp_utc", "elapsed_time_seconds", "point_number",
    "latitude", "longitude", "altitude_ft", "ground_speed_kt", "track_deg",
    "vertical_speed_fpm", "delta_time_seconds", "distance_from_previous_km",
    "bearing_from_previous_deg", "horizontal_speed_kmh", "acceleration_mps2",
    "turn_rate_deg_per_sec", "phase_of_flight", "point_observed", "data_origin",
    "source_provider", "source_record_id",
]
METADATA_COLUMNS = [
    "trajectory_id", "flight_id", "aircraft_id", "icao24", "registration",
    "flight_number", "call_sign", "airline_name", "airline_iata", "airline_icao",
    "aircraft_model", "aircraft_type", "origin_icao", "destination_icao",
    "start_timestamp_utc", "end_timestamp_utc", "duration_seconds", "point_count",
    "route", "trajectory_quality_score", "quality_flags", "data_origin", "split",
]


def text(value: Any) -> str:
    if pd.isna(value):
        return ""
    value = str(value).strip()
    return "" if value.lower() in {"", "nan", "none", "null"} else value


def first_nonempty(series: pd.Series) -> str:
    for value in series:
        value = text(value)
        if value:
            return value
    return ""


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return EARTH_RADIUS_KM * 2 * math.asin(math.sqrt(a))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    y = math.sin(lon2 - lon1) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def trajectory_id(row: pd.Series) -> str:
    existing = text(row.get("trajectory_id"))
    if existing:
        return existing
    identity = "|".join(text(row.get(key)) for key in ("aircraft_id", "mode_s", "registration", "flight_number", "airport_source"))
    return "derived_" + hashlib.sha256(identity.encode()).hexdigest()[:20]


def add_kinematics(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["trajectory_id", "timestamp_utc", "source_record_id"], kind="stable").copy()
    grouped = df.groupby("trajectory_id", sort=False)
    df["elapsed_time_seconds"] = (df["timestamp_utc"] - grouped["timestamp_utc"].transform("min")).dt.total_seconds()
    previous = grouped[["timestamp_utc", "latitude", "longitude", "altitude_ft", "track_deg"]].shift()
    df["delta_time_seconds"] = (df["timestamp_utc"] - previous["timestamp_utc"]).dt.total_seconds()
    df["distance_from_previous_km"] = [
        haversine_km(a, b, c, d) if pd.notna(a) and pd.notna(b) and pd.notna(c) and pd.notna(d) else math.nan
        for a, b, c, d in zip(previous.latitude, previous.longitude, df.latitude, df.longitude)
    ]
    df["bearing_from_previous_deg"] = [
        bearing_deg(a, b, c, d) if pd.notna(a) and pd.notna(b) and pd.notna(c) and pd.notna(d) else math.nan
        for a, b, c, d in zip(previous.latitude, previous.longitude, df.latitude, df.longitude)
    ]
    hours = df["delta_time_seconds"] / 3600
    df["horizontal_speed_kmh"] = df["distance_from_previous_km"] / hours
    vertical_mps = (df["altitude_ft"] - previous["altitude_ft"]) * 0.3048 / df["delta_time_seconds"]
    previous_speed = grouped["horizontal_speed_kmh"].shift() / 3.6
    df["acceleration_mps2"] = (df["horizontal_speed_kmh"] / 3.6 - previous_speed) / df["delta_time_seconds"]
    track = df["track_deg"].where(df["track_deg"].notna(), df["bearing_from_previous_deg"])
    previous_track = grouped["track_deg"].shift().where(grouped["track_deg"].shift().notna(), grouped["bearing_from_previous_deg"].shift())
    df["turn_rate_deg_per_sec"] = ((track - previous_track + 180) % 360 - 180) / df["delta_time_seconds"]
    df["vertical_speed_fpm"] = df["vertical_speed_fpm"].where(df["vertical_speed_fpm"].notna(), vertical_mps * 196.850394)
    return df


def phase(row: pd.Series) -> str:
    altitude, vertical = row.altitude_ft, row.vertical_speed_fpm
    if pd.isna(altitude):
        return "unknown"
    if altitude < 3000 and pd.notna(vertical) and vertical < -300:
        return "approach"
    if pd.notna(vertical) and vertical > 300:
        return "climb"
    if pd.notna(vertical) and vertical < -300:
        return "descent"
    if altitude >= 18000:
        return "cruise_or_level"
    return "level_or_terminal"


def make_metadata(points: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for tid, group in points.groupby("trajectory_id", sort=False):
        first, last = group.iloc[0], group.iloc[-1]
        flags: list[str] = []
        if len(group) < 3: flags.append("short_sequence")
        if group.delta_time_seconds.dropna().nunique() > 1: flags.append("irregular_sampling")
        if group[["ground_speed_kt", "track_deg", "vertical_speed_fpm"]].isna().any().any(): flags.append("missing_kinematics")
        if group.suspicious_point.any(): flags.append("suspicious_point")
        completeness = group[["latitude", "longitude", "altitude_ft", "ground_speed_kt", "track_deg", "vertical_speed_fpm"]].notna().mean().mean()
        temporal = 1.0 if (group.delta_time_seconds.dropna() > 0).all() else 0.0
        spatial = 1.0 - min(1.0, group.suspicious_point.mean())
        quality = round(float(0.55 * completeness + 0.25 * temporal + 0.20 * spatial), 3)
        origin, destination = text(first.departure_icao), text(first.arrival_icao)
        rows.append({
            "trajectory_id": tid, "flight_id": text(first.flight_number) or tid,
            "aircraft_id": text(first.aircraft_id), "icao24": text(first.mode_s), "registration": text(first.registration),
            "flight_number": text(first.flight_number), "call_sign": text(first.call_sign),
            "airline_name": text(first.airline_name), "airline_iata": text(first.airline_iata), "airline_icao": text(first.airline_icao),
            "aircraft_model": text(first.aircraft_model), "aircraft_type": text(first.aircraft_type),
            "origin_icao": origin, "destination_icao": destination, "start_timestamp_utc": first.timestamp_utc,
            "end_timestamp_utc": last.timestamp_utc, "duration_seconds": (last.timestamp_utc - first.timestamp_utc).total_seconds(),
            "point_count": len(group), "route": f"{origin}-{destination}" if origin or destination else "",
            "trajectory_quality_score": quality, "quality_flags": ";".join(flags), "data_origin": "observed",
        })
    return pd.DataFrame(rows, columns=METADATA_COLUMNS[:-1])


def assign_splits(metadata: pd.DataFrame) -> pd.DataFrame:
    metadata = metadata.sort_values(["start_timestamp_utc", "trajectory_id"], kind="stable").copy()
    count = len(metadata)
    metadata["split"] = "train"
    if count < 3:
        return metadata
    train_end = max(1, int(count * .70))
    validation_end = max(train_end + 1, int(count * .85))
    metadata.loc[metadata.index[train_end:validation_end], "split"] = "validation"
    metadata.loc[metadata.index[validation_end:], "split"] = "test"
    return metadata


def build(input_paths: list[Path], output: Path) -> dict[str, Any]:
    frames = []
    for input_path in input_paths:
        frame = pd.read_csv(input_path, dtype="string", keep_default_na=False)
        frame["source_record_id"] = [f"{input_path.name}:{index}" for index in frame.index]
        frames.append(frame)
    raw = pd.concat(frames, ignore_index=True, sort=False)
    # Inputs from older collection experiments may legitimately omit enrichment
    # fields.  Make that absence explicit instead of failing or inventing data.
    for column in (
        "aircraft_id", "mode_s", "registration", "flight_number", "call_sign",
        "airline_name", "airline_iata", "airline_icao", "aircraft_model",
        "aircraft_type", "departure_icao", "arrival_icao", "source_provider",
        "reported_at_utc", "snapshot_timestamp_utc", "vertical_speed_fpm", "point_number",
    ):
        if column not in raw:
            raw[column] = ""
    # ``format='mixed'`` is intentional: legacy collections mix empty strings
    # with ISO-8601 values and pandas otherwise infers one incompatible format
    # for the whole column.
    raw["timestamp_utc"] = pd.to_datetime(raw.get("observation_time"), utc=True, errors="coerce", format="mixed")
    raw["timestamp_utc"] = raw["timestamp_utc"].fillna(pd.to_datetime(raw.get("reported_at_utc"), utc=True, errors="coerce", format="mixed"))
    raw["timestamp_utc"] = raw["timestamp_utc"].fillna(pd.to_datetime(raw.get("snapshot_timestamp_utc"), utc=True, errors="coerce", format="mixed"))
    for column in ("latitude", "longitude", "altitude_ft", "ground_speed_kt", "heading_deg", "vertical_speed_fpm"):
        raw[column] = pd.to_numeric(raw.get(column), errors="coerce")
    raw["trajectory_id"] = raw.apply(trajectory_id, axis=1)
    raw["track_deg"] = raw["heading_deg"] % 360
    raw["source_provider"] = raw.get("source_provider", "aerodatabox").replace("", "aerodatabox")
    raw["point_observed"] = True
    raw["data_origin"] = "observed"
    # Pandas nullable booleans propagate <NA>; make missing coordinates an
    # explicit invalid condition so they are retained in the rejection audit.
    valid = (raw.timestamp_utc.notna() & raw.latitude.between(-90, 90) & raw.longitude.between(-180, 180)).fillna(False)
    rejected = raw.loc[~valid].copy()
    rejected["rejection_reason"] = "invalid_timestamp_or_coordinates"
    points = raw.loc[valid].copy()
    before_dedup = len(points)
    points = points.drop_duplicates(subset=["trajectory_id", "timestamp_utc", "latitude", "longitude"], keep="first")
    points = add_kinematics(points)
    # Division by a zero/invalid interval is not a valid kinematic observation.
    # Keep the point, but make the derived value explicitly missing and flag it.
    numeric_derived = ["horizontal_speed_kmh", "acceleration_mps2", "turn_rate_deg_per_sec"]
    points[numeric_derived] = points[numeric_derived].replace([math.inf, -math.inf], math.nan)
    points["suspicious_point"] = (
        (points.delta_time_seconds <= 0) | (points.horizontal_speed_kmh > 1300) |
        (points.vertical_speed_fpm.abs() > 12000) | (points.acceleration_mps2.abs() > 15) |
        (points.turn_rate_deg_per_sec.abs() > 10)
    ).fillna(False)
    points["phase_of_flight"] = points.apply(phase, axis=1)
    metadata = assign_splits(make_metadata(points))
    points = points.merge(metadata[["trajectory_id", "split"]], on="trajectory_id", how="left", validate="many_to_one")
    output.mkdir(parents=True, exist_ok=True)
    rejected.to_parquet(output / "rejected_records.parquet", index=False)
    metadata.to_parquet(output / "trajectory_metadata.parquet", index=False)
    points[POINT_COLUMNS].to_parquet(output / "trajectory_points.parquet", index=False)
    for split, filename in (("train", "train.parquet"), ("validation", "validation.parquet"), ("test", "test.parquet")):
        points.loc[points.split.eq(split), POINT_COLUMNS].to_parquet(output / filename, index=False)
    train = points.loc[points.split.eq("train")]
    normalization = {}
    for column in ("latitude", "longitude", "altitude_ft", "ground_speed_kt", "track_deg", "vertical_speed_fpm", "horizontal_speed_kmh", "acceleration_mps2", "turn_rate_deg_per_sec"):
        values = train[column].replace([math.inf, -math.inf], math.nan).dropna()
        if not values.empty:
            std = values.std()
            normalization[column] = {"mean": float(values.mean()), "std": None if pd.isna(std) else float(std), "fit_split": "train", "transformation": "zscore"}
    (output / "normalization.json").write_text(json.dumps(normalization, indent=2), encoding="utf-8")
    schema = {"trajectory_metadata": METADATA_COLUMNS, "trajectory_points": POINT_COLUMNS, "timestamp_convention": "timezone-aware UTC", "data_origin": "observed AeroDataBox FIDS location observations; never interpolated"}
    (output / "feature_schema.json").write_text(json.dumps(schema, indent=2), encoding="utf-8")
    dt = points.delta_time_seconds.dropna()
    statistics = {"input_rows": len(raw), "valid_point_rows": len(points), "rejected_rows": len(rejected), "deduplicated_rows_removed": before_dedup - len(points), "trajectories": len(metadata), "routes": int(metadata.route.replace("", pd.NA).nunique()), "aircraft": int(metadata.aircraft_id.replace("", pd.NA).nunique()), "time_coverage_utc": [str(points.timestamp_utc.min()), str(points.timestamp_utc.max())], "sampling_interval_seconds": {"min": float(dt.min()) if len(dt) else None, "median": float(dt.median()) if len(dt) else None, "max": float(dt.max()) if len(dt) else None}, "split_trajectories": metadata.split.value_counts().to_dict(), "suspicious_points": int(points.suspicious_point.sum()), "missing_pct": {key: round(float(points[key].isna().mean() * 100), 3) for key in POINT_COLUMNS if key in points}}
    (output / "dataset_statistics.json").write_text(json.dumps(statistics, indent=2), encoding="utf-8")
    (output / "quality_report.json").write_text(json.dumps(statistics, indent=2), encoding="utf-8")
    html = "<html><body><h1>Trajectory gold dataset quality report</h1><pre>" + json.dumps(statistics, indent=2) + "</pre></body></html>"
    (output / "quality_report.html").write_text(html, encoding="utf-8")
    return statistics


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, action="append", default=None,
                        help="Input trajectory CSV; repeat for multiple sources. Defaults to the two clean source datasets.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    stats = build(args.input or DEFAULT_INPUTS, args.output)
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
