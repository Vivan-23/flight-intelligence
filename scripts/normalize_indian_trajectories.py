"""
Normalize the already-collected Indian AeroDataBox trajectory observations.

IMPORTANT:
- NO API calls.
- Does NOT reread JSON.
- Does NOT discard flight records without positions.
- Converts the Indian CSV into the canonical trajectory schema.
- Normalizes timestamps, numeric fields, IDs, routes and trajectory keys.
- Adds trajectory features only where an actual position exists.

Input:
    data/raw/aerodatabox/trajectories/trajectory_observations_indian.csv

Output:
    data/processed/aerodatabox/indian_trajectory_points.csv

Run:
    python scripts/normalize_indian_trajectories.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


# =========================================================
# PROJECT SETUP
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "aerodatabox"
    / "trajectories"
    / "trajectory_observations_indian.csv"
)

OUTPUT_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "aerodatabox"
    / "indian_trajectory_points.csv"
)


# =========================================================
# CANONICAL OUTPUT SCHEMA
# =========================================================

OUTPUT_COLUMNS = [

    # -----------------------------------------------------
    # Identity
    # -----------------------------------------------------

    "aircraft_id",
    "mode_s",
    "registration",
    "flight_number",
    "call_sign",

    # -----------------------------------------------------
    # Airline
    # -----------------------------------------------------

    "airline_name",
    "airline_iata",
    "airline_icao",

    # -----------------------------------------------------
    # Flight
    # -----------------------------------------------------

    "flight_status",
    "flight_direction",

    # -----------------------------------------------------
    # Route
    # -----------------------------------------------------

    "departure_icao",
    "arrival_icao",
    "departure_iata",
    "arrival_iata",

    # -----------------------------------------------------
    # Aircraft
    # -----------------------------------------------------

    "aircraft_model",

    # -----------------------------------------------------
    # Movement
    # -----------------------------------------------------

    "scheduled_time_utc",
    "scheduled_time_local",

    # -----------------------------------------------------
    # Telemetry
    # -----------------------------------------------------

    "latitude",
    "longitude",
    "altitude_ft",
    "altitude_source",
    "ground_speed_kt",
    "heading_deg",
    "vertical_speed_fpm",

    # -----------------------------------------------------
    # Observation
    # -----------------------------------------------------

    "reported_at_utc",
    "observation_time",
    "snapshot_timestamp_utc",
    "airport_source",

    # -----------------------------------------------------
    # Provenance
    # -----------------------------------------------------

    "source_dataset",

    # -----------------------------------------------------
    # Trajectory identity
    # -----------------------------------------------------

    "trajectory_id",
    "physical_trajectory_id",

    # -----------------------------------------------------
    # Trajectory features
    # -----------------------------------------------------

    "point_number",
    "time_gap_minutes",
    "elapsed_minutes",

    # -----------------------------------------------------
    # Quality
    # -----------------------------------------------------

    "has_position",
    "has_altitude",
    "has_speed",
    "has_heading",
    "has_route",
    "data_quality",
]


# =========================================================
# HELPERS
# =========================================================

def clean_string(value):
    """Return clean string or empty value."""

    if pd.isna(value):
        return ""

    value = str(value).strip()

    return value if value else ""


def normalize_timestamp(series: pd.Series) -> pd.Series:
    """
    Normalize mixed timestamp formats.

    Handles examples such as:

        20260818T081136Z
        20260818T082150Z
        18-08-2026 08:21
        2026-08-18 06:58Z
        2026-08-18 12:28+05:30
    """

    return pd.to_datetime(
        series,
        format="mixed",
        utc=True,
        errors="coerce",
    )


def numeric_column(
    df: pd.DataFrame,
    column: str,
) -> None:

    if column not in df.columns:
        df[column] = pd.NA

    df[column] = pd.to_numeric(
        df[column],
        errors="coerce",
    )


# =========================================================
# LOAD
# =========================================================

def load_data() -> pd.DataFrame:

    if not INPUT_PATH.exists():

        raise FileNotFoundError(
            f"\nInput file not found:\n{INPUT_PATH}\n"
        )

    print("=" * 72)
    print("INDIAN TRAJECTORY NORMALIZER")
    print("=" * 72)

    print(f"Input:\n{INPUT_PATH}")
    print("Network/API calls: NONE")
    print()

    df = pd.read_csv(
        INPUT_PATH,
        low_memory=False,
    )

    print(
        f"Rows loaded: {len(df):,}"
    )

    print(
        f"Columns loaded: {len(df.columns)}"
    )

    return df


# =========================================================
# NORMALIZATION
# =========================================================

def normalize(df: pd.DataFrame) -> pd.DataFrame:

    # -----------------------------------------------------
    # Make sure expected source columns exist
    # -----------------------------------------------------

    source_columns = [
        "aircraft_id",
        "mode_s",
        "registration",
        "flight_number",
        "call_sign",
        "airline_name",
        "airline_iata",
        "airline_icao",
        "flight_status",
        "movement_type",
        "departure_icao",
        "arrival_icao",
        "departure_iata",
        "arrival_iata",
        "scheduled_movement_time_utc",
        "scheduled_movement_time_local",
        "latitude",
        "longitude",
        "altitude_ft",
        "speed_kts",
        "heading_deg",
        "vertical_speed_fpm",
        "reported_at_utc",
        "snapshot_timestamp_utc",
        "airport_source",
    ]

    for column in source_columns:

        if column not in df.columns:

            df[column] = pd.NA

    # -----------------------------------------------------
    # String fields
    # -----------------------------------------------------

    string_columns = [
        "aircraft_id",
        "mode_s",
        "registration",
        "flight_number",
        "call_sign",
        "airline_name",
        "airline_iata",
        "airline_icao",
        "flight_status",
        "movement_type",
        "departure_icao",
        "arrival_icao",
        "departure_iata",
        "arrival_iata",
        "airport_source",
    ]

    for column in string_columns:

        df[column] = df[column].apply(
            clean_string
        )

    # -----------------------------------------------------
    # Uppercase aviation identifiers
    # -----------------------------------------------------

    uppercase_columns = [
        "mode_s",
        "registration",
        "airline_iata",
        "airline_icao",
        "departure_icao",
        "arrival_icao",
        "departure_iata",
        "arrival_iata",
        "airport_source",
    ]

    for column in uppercase_columns:

        df[column] = (
            df[column]
            .astype("string")
            .str.upper()
            .fillna("")
        )

    # -----------------------------------------------------
    # Numeric fields
    # -----------------------------------------------------

    numeric_columns = [
        "latitude",
        "longitude",
        "altitude_ft",
        "speed_kts",
        "heading_deg",
        "vertical_speed_fpm",
    ]

    for column in numeric_columns:

        numeric_column(
            df,
            column,
        )

    # -----------------------------------------------------
    # Timestamps
    # -----------------------------------------------------

    df["reported_at_utc"] = normalize_timestamp(
        df["reported_at_utc"]
    )

    df["snapshot_timestamp_utc"] = normalize_timestamp(
        df["snapshot_timestamp_utc"]
    )

    df["scheduled_movement_time_utc"] = normalize_timestamp(
        df["scheduled_movement_time_utc"]
    )

    df["scheduled_movement_time_local"] = normalize_timestamp(
        df["scheduled_movement_time_local"]
    )

    # -----------------------------------------------------
    # Observation timestamp
    #
    # Prefer actual telemetry timestamp.
    # Fall back to snapshot timestamp.
    # -----------------------------------------------------

    df["observation_time"] = (
        df["reported_at_utc"]
        .combine_first(
            df["snapshot_timestamp_utc"]
        )
    )

    # -----------------------------------------------------
    # Flight direction
    # -----------------------------------------------------

    df["flight_direction"] = (
        df["movement_type"]
        .replace(
            {
                "departures": "departure",
                "arrivals": "arrival",
            }
        )
    )

    # -----------------------------------------------------
    # Fields unavailable in this CSV
    #
    # IMPORTANT:
    # Do NOT invent them.
    # -----------------------------------------------------

    df["aircraft_model"] = ""

    # -----------------------------------------------------
    # Altitude source
    #
    # The original collector extracted altitude_ft from
    # AeroDataBox pressureAltitude.feet.
    # -----------------------------------------------------

    df["altitude_source"] = ""

    altitude_available = (
        df["altitude_ft"].notna()
    )

    df.loc[
        altitude_available,
        "altitude_source",
    ] = "pressure_altitude"

    # -----------------------------------------------------
    # Rename movement fields to canonical names
    # -----------------------------------------------------

    df["scheduled_time_utc"] = (
        df["scheduled_movement_time_utc"]
    )

    df["scheduled_time_local"] = (
        df["scheduled_movement_time_local"]
    )

    df["ground_speed_kt"] = (
        df["speed_kts"]
    )

    # -----------------------------------------------------
    # Quality flags
    # -----------------------------------------------------

    df["has_position"] = (
        df["latitude"].notna()
        & df["longitude"].notna()
    )

    df["has_altitude"] = (
        df["altitude_ft"].notna()
    )

    df["has_speed"] = (
        df["ground_speed_kt"].notna()
    )

    df["has_heading"] = (
        df["heading_deg"].notna()
    )

    df["has_route"] = (
        df["departure_icao"].ne("")
        & df["arrival_icao"].ne("")
    )

    # -----------------------------------------------------
    # Data quality classification
    # -----------------------------------------------------

    def quality(row):

        if not row["has_position"]:

            return "flight_only"

        required = [
            row["flight_number"] != "",
            row["aircraft_id"] != "",
            row["has_route"],
            row["has_position"],
            row["observation_time"] is not pd.NaT,
        ]

        telemetry_count = sum(
            [
                row["has_altitude"],
                row["has_speed"],
                row["has_heading"],
            ]
        )

        if all(required) and telemetry_count == 3:
            return "gold"

        if all(required):
            return "silver"

        return "partial"

    df["data_quality"] = df.apply(
        quality,
        axis=1,
    )

    # -----------------------------------------------------
    # Trajectory identity
    # -----------------------------------------------------
    #
    # aircraft + flight + route
    #
    # This is more stable than flight number alone.
    # -----------------------------------------------------

    def make_trajectory_id(row):

        values = [
            row["aircraft_id"],
            row["flight_number"],
            row["departure_icao"],
            row["arrival_icao"],
        ]

        values = [
            value
            for value in values
            if value
        ]

        return "|".join(values)

    df["trajectory_id"] = df.apply(
        make_trajectory_id,
        axis=1,
    )

    # Physical aircraft route regardless of flight number.

    def make_physical_id(row):

        values = [
            row["aircraft_id"],
            row["departure_icao"],
            row["arrival_icao"],
        ]

        values = [
            value
            for value in values
            if value
        ]

        return "|".join(values)

    df["physical_trajectory_id"] = df.apply(
        make_physical_id,
        axis=1,
    )

    # -----------------------------------------------------
    # Source
    # -----------------------------------------------------

    df["source_dataset"] = (
        "aerodatabox_indian"
    )

    return df


# =========================================================
# DEDUPLICATION
# =========================================================

def deduplicate(df: pd.DataFrame) -> pd.DataFrame:

    if df.empty:
        return df

    before = len(df)

    # Only deduplicate actual telemetry observations.
    #
    # Flight-only records are retained because they may be
    # useful later for enrichment using AirLabs,
    # Aviationstack or FlightAware.

    telemetry = df[
        df["has_position"]
    ].copy()

    non_telemetry = df[
        ~df["has_position"]
    ].copy()

    if not telemetry.empty:

        telemetry = telemetry.drop_duplicates(
            subset=[
                "aircraft_id",
                "flight_number",
                "departure_icao",
                "arrival_icao",
                "observation_time",
                "latitude",
                "longitude",
            ],
            keep="first",
        )

    df = pd.concat(
        [
            telemetry,
            non_telemetry,
        ],
        ignore_index=True,
    )

    removed = before - len(df)

    print(
        f"Duplicate telemetry rows removed: {removed:,}"
    )

    return df


# =========================================================
# TRAJECTORY FEATURES
# =========================================================

def add_trajectory_features(
    df: pd.DataFrame,
) -> pd.DataFrame:

    if df.empty:
        return df

    # -----------------------------------------------------
    # Only actual position records become trajectory points.
    # -----------------------------------------------------

    position_mask = (
        df["has_position"]
        & df["trajectory_id"].ne("")
    )

    telemetry = df[
        position_mask
    ].copy()

    other = df[
        ~position_mask
    ].copy()

    if not telemetry.empty:

        telemetry = telemetry.sort_values(
            [
                "flight_number",
                "trajectory_id",
                "observation_time",
                "snapshot_timestamp_utc",
            ]
        ).reset_index(drop=True)

        grouped = telemetry.groupby(
            "trajectory_id",
            sort=False,
        )

        telemetry["point_number"] = (
            grouped.cumcount() + 1
        )

        previous_time = (
            grouped["observation_time"]
            .shift(1)
        )

        telemetry["time_gap_minutes"] = (
            (
                telemetry["observation_time"]
                - previous_time
            )
            .dt.total_seconds()
            / 60
        ).round(3)

        first_time = (
            grouped["observation_time"]
            .transform("min")
        )

        telemetry["elapsed_minutes"] = (
            (
                telemetry["observation_time"]
                - first_time
            )
            .dt.total_seconds()
            / 60
        ).round(3)

    # Flight-only observations do not get fake point numbers.

    other["point_number"] = pd.NA
    other["time_gap_minutes"] = pd.NA
    other["elapsed_minutes"] = pd.NA

    return pd.concat(
        [
            telemetry,
            other,
        ],
        ignore_index=True,
    )


# =========================================================
# FORMAT TIMESTAMPS
# =========================================================

def format_timestamps(
    df: pd.DataFrame,
) -> pd.DataFrame:

    timestamp_columns = [
        "reported_at_utc",
        "observation_time",
        "snapshot_timestamp_utc",
        "scheduled_time_utc",
        "scheduled_time_local",
    ]

    for column in timestamp_columns:

        df[column] = df[column].apply(
            lambda value:
            value.isoformat().replace(
                "+00:00",
                "Z",
            )
            if pd.notna(value)
            else ""
        )

    return df


# =========================================================
# MAIN
# =========================================================

def main() -> int:

    df = load_data()

    print()
    print("Normalizing...")
    
    df = normalize(df)

    print(
        f"Rows after normalization: {len(df):,}"
    )

    df = deduplicate(df)

    df = add_trajectory_features(df)

    # -----------------------------------------------------
    # Stable output ordering
    # -----------------------------------------------------

    df = df.sort_values(
        by=[
            "flight_number",
            "trajectory_id",
            "observation_time",
        ],
        na_position="last",
    ).reset_index(drop=True)

    # -----------------------------------------------------
    # Ensure schema
    # -----------------------------------------------------

    for column in OUTPUT_COLUMNS:

        if column not in df.columns:
            df[column] = ""

    df = df[
        OUTPUT_COLUMNS
    ]

    # -----------------------------------------------------
    # String identifiers
    # -----------------------------------------------------

    identifier_columns = [
        "aircraft_id",
        "mode_s",
        "registration",
        "flight_number",
        "call_sign",
        "trajectory_id",
        "physical_trajectory_id",
    ]

    for column in identifier_columns:

        df[column] = (
            df[column]
            .astype("string")
            .fillna("")
        )

    # -----------------------------------------------------
    # Format timestamps
    # -----------------------------------------------------

    df = format_timestamps(df)

    # -----------------------------------------------------
    # Empty values instead of NaN
    # -----------------------------------------------------

    df = df.where(
        pd.notna(df),
        "",
    )

    # -----------------------------------------------------
    # Save
    # -----------------------------------------------------

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    df.to_csv(
        OUTPUT_PATH,
        index=False,
        encoding="utf-8",
        lineterminator="\n",
    )

    # =====================================================
    # SUMMARY
    # =====================================================

    print()
    print("=" * 72)
    print("NORMALIZATION COMPLETE")
    print("=" * 72)

    print(
        f"Input rows:             {len(pd.read_csv(INPUT_PATH, low_memory=False)):,}"
    )

    print(
        f"Output rows:            {len(df):,}"
    )

    print(
        f"Position observations:  "
        f"{df['has_position'].eq(True).sum():,}"
    )

    print(
        f"Gold:                   "
        f"{df['data_quality'].eq('gold').sum():,}"
    )

    print(
        f"Silver:                 "
        f"{df['data_quality'].eq('silver').sum():,}"
    )

    print(
        f"Flight-only:            "
        f"{df['data_quality'].eq('flight_only').sum():,}"
    )

    print(
        f"Unique aircraft:        "
        f"{df['aircraft_id'].replace('', pd.NA).nunique():,}"
    )

    print(
        f"Unique flights:         "
        f"{df['flight_number'].replace('', pd.NA).nunique():,}"
    )

    print(
        f"Unique trajectories:    "
        f"{df['trajectory_id'].replace('', pd.NA).nunique():,}"
    )

    print()
    print(
        f"Output:\n{OUTPUT_PATH}"
    )

    print("=" * 72)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())