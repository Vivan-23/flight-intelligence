"""
Normalize + merge Indian and international AeroDataBox trajectory CSVs.

No API/network calls.

What this does:
- Reads the two existing CSV datasets.
- Normalizes both into one canonical UNION schema.
- Adds missing columns as blank values.
- Preserves useful values already present.
- Adds source_provider = "aerodatabox" when absent.
- Removes only exact duplicate rows.
- Does NOT remove rows just because they contain nulls.
- Produces one merged dataset for later gap analysis/enrichment.

Run from project root:

    python scripts/merge_aerodatabox_trajectories.py

Or:

    python scripts/merge_aerodatabox_trajectories.py ^
        --indian data/processed/trajectory_points_indian.csv ^
        --international data/processed/trajectory_points_international.csv ^
        --output data/processed/aerodatabox_trajectories_merged.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


# ============================================================
# CANONICAL UNION SCHEMA
# ============================================================

CANONICAL_COLUMNS = [
    # Existing dataset index
    "index",

    # Identity
    "aircraft_id",
    "mode_s",
    "registration",
    "flight_number",
    "call_sign",

    # Airline
    "airline_name",
    "airline_iata",
    "airline_icao",

    # Flight / route
    "flight_status",
    "flight_direction",
    "codeshare_status",
    "is_cargo",
    "departure_icao",
    "arrival_icao",
    "departure_iata",
    "arrival_iata",
    "departure_name",
    "arrival_name",

    # Aircraft
    "aircraft_model",
    "aircraft_type",

    # Movement
    "terminal",
    "scheduled_time_utc",
    "scheduled_time_local",
    "revised_time_utc",
    "revised_time_local",
    "runway_time_utc",
    "runway_time_local",
    "data_quality",

    # Telemetry
    "latitude",
    "longitude",
    "altitude_ft",
    "altitude_source",
    "pressure_altitude_ft",
    "ground_speed_kt",
    "speed_kts",
    "heading_deg",
    "vertical_speed_fpm",

    # Observation / provenance
    "reported_at_utc",
    "observation_time",
    "snapshot_timestamp_utc",
    "snapshot_index",
    "snapshot_name",
    "airport_source",
    "source_provider",

    # Trajectory
    "trajectory_id",
    "physical_trajectory_id",
    "point_number",
    "time_gap_minutes",
    "elapsed_minutes",

    # Future quality/enrichment fields
    "telemetry_completeness",
    "data_completeness_score",
]


STRING_COLUMNS = [
    "aircraft_id",
    "mode_s",
    "registration",
    "flight_number",
    "call_sign",
    "airline_name",
    "airline_iata",
    "airline_icao",
    "flight_status",
    "flight_direction",
    "codeshare_status",
    "departure_icao",
    "arrival_icao",
    "departure_iata",
    "arrival_iata",
    "departure_name",
    "arrival_name",
    "aircraft_model",
    "aircraft_type",
    "terminal",
    "scheduled_time_utc",
    "scheduled_time_local",
    "revised_time_utc",
    "revised_time_local",
    "runway_time_utc",
    "runway_time_local",
    "data_quality",
    "altitude_source",
    "reported_at_utc",
    "observation_time",
    "snapshot_timestamp_utc",
    "snapshot_name",
    "airport_source",
    "source_provider",
    "trajectory_id",
    "physical_trajectory_id",
    "telemetry_completeness",
]


NUMERIC_COLUMNS = [
    "index",
    "is_cargo",
    "latitude",
    "longitude",
    "altitude_ft",
    "pressure_altitude_ft",
    "ground_speed_kt",
    "speed_kts",
    "heading_deg",
    "vertical_speed_fpm",
    "snapshot_index",
    "point_number",
    "time_gap_minutes",
    "elapsed_minutes",
    "data_completeness_score",
]


# ============================================================
# READING
# ============================================================

def read_dataset(path: Path, label: str) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"{label} CSV does not exist:\n{path}"
        )

    df = pd.read_csv(
        path,
        dtype="string",
        keep_default_na=False,
    )

    # Remove accidental whitespace around column names.
    df.columns = [
        str(column).strip()
        for column in df.columns
    ]

    print(f"{label}")
    print("-" * 60)
    print(f"Path    : {path}")
    print(f"Rows    : {len(df):,}")
    print(f"Columns : {len(df.columns)}")
    print()

    return df


# ============================================================
# NORMALIZATION
# ============================================================

def normalize_dataset(
    df: pd.DataFrame,
    provider: str,
) -> pd.DataFrame:
    df = df.copy()

    # --------------------------------------------------------
    # Add missing canonical columns.
    # --------------------------------------------------------
    for column in CANONICAL_COLUMNS:
        if column not in df.columns:
            df[column] = ""

    # --------------------------------------------------------
    # Provider provenance.
    # --------------------------------------------------------
    provider_values = (
        df["source_provider"]
        .astype("string")
        .fillna("")
        .str.strip()
    )

    df["source_provider"] = provider_values.mask(
        provider_values == "",
        provider,
    )

    # --------------------------------------------------------
    # Keep IDs/codes explicitly as strings.
    # --------------------------------------------------------
    for column in STRING_COLUMNS:
        df[column] = (
            df[column]
            .astype("string")
            .fillna("")
            .str.strip()
        )

    # --------------------------------------------------------
    # Normalize machine-readable codes.
    # --------------------------------------------------------
    for column in [
        "mode_s",
        "registration",
        "airline_iata",
        "airline_icao",
        "departure_icao",
        "arrival_icao",
        "departure_iata",
        "arrival_iata",
        "airport_source",
    ]:
        df[column] = df[column].str.upper()

    # --------------------------------------------------------
    # Numeric fields.
    # Empty/unparseable values become NaN internally.
    # They are written as blanks at the end.
    # --------------------------------------------------------
    for column in NUMERIC_COLUMNS:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )

    # --------------------------------------------------------
    # Do not allow duplicate column names.
    # If an input somehow contains duplicate names, fail loudly
    # rather than silently choosing the wrong data.
    # --------------------------------------------------------
    if df.columns.duplicated().any():
        duplicates = (
            df.columns[df.columns.duplicated()]
            .tolist()
        )
        raise ValueError(
            f"Duplicate columns detected: {duplicates}"
        )

    return df[CANONICAL_COLUMNS].copy()


# ============================================================
# QUALITY REPORT
# ============================================================

def quality_report(
    df: pd.DataFrame,
    label: str,
) -> None:

    print(f"{label} QUALITY")
    print("-" * 60)

    print(f"Rows                       : {len(df):,}")

    print(
        "Unique aircraft IDs        : "
        f"{df['aircraft_id'].replace('', pd.NA).nunique():,}"
    )

    print(
        "Unique flight numbers      : "
        f"{df['flight_number'].replace('', pd.NA).nunique():,}"
    )

    print(
        "Missing aircraft_id        : "
        f"{(df['aircraft_id'] == '').sum():,}"
    )

    print(
        "Missing flight_number      : "
        f"{(df['flight_number'] == '').sum():,}"
    )

    print(
        "Missing coordinates        : "
        f"{df[['latitude', 'longitude']].isna().any(axis=1).sum():,}"
    )

    print(
        "Missing route endpoint     : "
        f"{df[['departure_icao', 'arrival_icao']].isna().any(axis=1).sum():,}"
    )

    print(
        "Missing observation time   : "
        f"{df['observation_time'].eq('').sum():,}"
    )

    complete_telemetry = (
        df[
            [
                "latitude",
                "longitude",
                "altitude_ft",
                "ground_speed_kt",
                "heading_deg",
                "observation_time",
            ]
        ]
        .notna()
        .all(axis=1)
    )

    print(
        "Complete telemetry rows    : "
        f"{complete_telemetry.sum():,}"
    )

    print()


# ============================================================
# MERGE
# ============================================================

def merge_datasets(
    indian_path: Path,
    international_path: Path,
    output_path: Path,
) -> None:

    indian_raw = read_dataset(
        indian_path,
        "INDIAN",
    )

    international_raw = read_dataset(
        international_path,
        "INTERNATIONAL",
    )

    indian = normalize_dataset(
        indian_raw,
        "aerodatabox",
    )

    international = normalize_dataset(
        international_raw,
        "aerodatabox",
    )

    print("=" * 72)
    print("NORMALIZED QUALITY")
    print("=" * 72)

    quality_report(
        indian,
        "INDIAN",
    )

    quality_report(
        international,
        "INTERNATIONAL",
    )

    # --------------------------------------------------------
    # CONCATENATE.
    #
    # This is deliberately NOT a SQL-style join.
    # Each row is an observed trajectory point.
    # --------------------------------------------------------
    merged = pd.concat(
        [
            indian,
            international,
        ],
        ignore_index=True,
    )

    rows_before_dedup = len(merged)

    # Only remove literally identical rows.
    # Do NOT deduplicate by flight number/aircraft/time here.
    # Those can be legitimate separate observations.
    merged = (
        merged
        .drop_duplicates(keep="first")
        .reset_index(drop=True)
    )

    exact_duplicates_removed = (
        rows_before_dedup - len(merged)
    )

    # --------------------------------------------------------
    # Rebuild the dataset index.
    # This is NOT point_number and NOT trajectory_id.
    # --------------------------------------------------------
    merged["index"] = range(len(merged))

    # Put index first and preserve canonical ordering.
    merged = merged[CANONICAL_COLUMNS]

    # --------------------------------------------------------
    # Blank missing values safely for CSV output.
    #
    # Pandas nullable numeric columns cannot accept "" directly.
    # Convert only at the final CSV-writing boundary.
    # --------------------------------------------------------
    for column in merged.columns:
        if pd.api.types.is_numeric_dtype(merged[column]):
            merged[column] = merged[column].astype(object)

    merged = merged.where(
        pd.notna(merged),
        "",
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    merged.to_csv(
        output_path,
        index=False,
        encoding="utf-8",
        lineterminator="\n",
    )

    # ========================================================
    # FINAL SUMMARY
    # ========================================================

    print("=" * 72)
    print("AERODATABOX MERGE COMPLETE")
    print("=" * 72)

    print(
        f"Indian rows                  : "
        f"{len(indian):,}"
    )

    print(
        f"International rows           : "
        f"{len(international):,}"
    )

    print(
        f"Rows before exact dedup      : "
        f"{rows_before_dedup:,}"
    )

    print(
        f"Exact duplicates removed     : "
        f"{exact_duplicates_removed:,}"
    )

    print(
        f"Final rows                   : "
        f"{len(merged):,}"
    )

    print(
        f"Canonical columns            : "
        f"{len(CANONICAL_COLUMNS)}"
    )

    print(
        f"Output                       : "
        f"{output_path}"
    )

    print()
    print("SOURCE PROVIDER")
    print("-" * 72)
    print(
        merged["source_provider"]
        .replace("", pd.NA)
        .value_counts(dropna=False)
        .to_string()
    )

    print()
    print("NEXT STAGE")
    print("-" * 72)
    print("1. Gap analysis")
    print("2. Identify which fields can be enriched")
    print("3. Use AirLabs / AviationStack / FlightAware selectively")
    print("4. Validate conflicting values")
    print("5. Build the Gold Dataset")
    print()
    print("NULL-CONTAINING ROWS WERE NOT REMOVED.")
    print("This file is the unified base dataset, not the Gold Dataset.")
    print("=" * 72)


# ============================================================
# CLI
# ============================================================

def main() -> int:

    parser = argparse.ArgumentParser(
        description=(
            "Normalize and merge Indian + international "
            "AeroDataBox trajectory CSVs."
        )
    )

    parser.add_argument(
        "--indian",
        type=Path,
        default=Path(
            "data/processed/trajectory_points_indian.csv"
        ),
    )

    parser.add_argument(
        "--international",
        type=Path,
        default=Path(
            "data/processed/trajectory_points_international.csv"
        ),
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "data/processed/aerodatabox_trajectories_merged.csv"
        ),
    )

    args = parser.parse_args()

    merge_datasets(
        args.indian,
        args.international,
        args.output,
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
