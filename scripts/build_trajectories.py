"""
Build meaningful aircraft trajectories from AeroDataBox observations.

Input:
    data/raw/.../trajectory_observations.csv

Outputs:
    data/processed/aerodatabox/trajectory_points.csv
    data/processed/aerodatabox/trajectories_summary.csv
    data/processed/aerodatabox/minimal_trajectories.csv

Logic:
    1. Keep observations with aircraft identity + valid latitude/longitude.
    2. Deduplicate the same aircraft appearing in multiple airport queries
       during the same snapshot.
    3. Group by aircraft + flight number.
    4. Sort chronologically.
    5. Split trajectories when the time gap exceeds MAX_GAP_MINUTES.
    6. Require >= 3 points for a meaningful trajectory.
    7. Assign trajectory quality tiers.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd


# ============================================================
# PROJECT PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "aerodatabox"
    / "trajectories"
    / "20260817T180205Z"
    / "trajectory_observations_fixed.csv"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "aerodatabox"
)

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True,
)


# ============================================================
# SETTINGS
# ============================================================

# Intended collection interval was ~10 minutes.
#
# We allow a 20-minute gap before declaring that continuity
# has been broken.
MAX_GAP_MINUTES = 20

# Minimum number of position observations for a meaningful
# trajectory.
MIN_TRAJECTORY_POINTS = 3


# ============================================================
# OUTPUT FILES
# ============================================================

TRAJECTORY_POINTS_FILE = (
    OUTPUT_DIR / "trajectory_points.csv"
)

TRAJECTORY_SUMMARY_FILE = (
    OUTPUT_DIR / "trajectories_summary.csv"
)

MINIMAL_TRAJECTORIES_FILE = (
    OUTPUT_DIR / "minimal_trajectories.csv"
)


# ============================================================
# HELPERS
# ============================================================

def clean_string_column(
    df: pd.DataFrame,
    column: str,
) -> None:

    if column in df.columns:

        df[column] = (
            df[column]
            .astype("string")
            .str.strip()
        )


def count_non_null(
    row: pd.Series,
) -> int:

    return int(
        row.notna().sum()
    )


# ============================================================
# LOAD DATA
# ============================================================

def load_data() -> pd.DataFrame:

    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Input file not found:\n{INPUT_FILE}"
        )

    print(
        f"Loading:\n{INPUT_FILE}"
    )

    df = pd.read_csv(
        INPUT_FILE
    )

    print(
        f"Rows loaded: {len(df):,}"
    )

    return df


# ============================================================
# CLEAN IDENTIFIERS
# ============================================================

def clean_identifiers(
    df: pd.DataFrame,
) -> pd.DataFrame:

    string_columns = [
        "aircraft_id",
        "mode_s",
        "registration",
        "flight_number",
        "call_sign",
        "airport_source",
    ]

    for column in string_columns:

        clean_string_column(
            df,
            column,
        )

    # --------------------------------------------------------
    # Aircraft identity
    # --------------------------------------------------------

    # Mode-S is preferred.
    #
    # aircraft_id was already created by the collection script,
    # but we rebuild it here so this processing step is robust.

    df["aircraft_key"] = (
        df["mode_s"]
        .fillna(
            df["registration"]
        )
    )

    df["aircraft_key"] = (
        df["aircraft_key"]
        .replace(
            {
                "": pd.NA,
                "nan": pd.NA,
                "None": pd.NA,
            }
        )
    )

    # --------------------------------------------------------
    # Flight number
    # --------------------------------------------------------

    df["flight_key"] = (
        df["flight_number"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    return df


# ============================================================
# VALID POSITION FILTER
# ============================================================

def keep_valid_positions(
    df: pd.DataFrame,
) -> pd.DataFrame:

    print(
        f"\nInitial observations: "
        f"{len(df):,}"
    )

    # --------------------------------------------------------
    # Aircraft identity required
    # --------------------------------------------------------

    df = df[
        df["aircraft_key"].notna()
    ].copy()

    print(
        f"After aircraft identity filter: "
        f"{len(df):,}"
    )

    # --------------------------------------------------------
    # Convert coordinates to numeric
    # --------------------------------------------------------

    df["latitude"] = pd.to_numeric(
        df["latitude"],
        errors="coerce",
    )

    df["longitude"] = pd.to_numeric(
        df["longitude"],
        errors="coerce",
    )

    # --------------------------------------------------------
    # Valid geographic range
    # --------------------------------------------------------

    valid_position = (
        df["latitude"].between(
            -90,
            90,
        )
        &
        df["longitude"].between(
            -180,
            180,
        )
    )

    df = df[
        valid_position
    ].copy()

    print(
        f"After valid position filter: "
        f"{len(df):,}"
    )

    return df


# ============================================================
# TIMESTAMP
# ============================================================

def create_timestamp(
    df: pd.DataFrame,
) -> pd.DataFrame:

    # Prefer the actual position timestamp.
    # Fall back to the snapshot timestamp.

    df["observation_time"] = (
        df["reported_at_utc"]
        .fillna(
            df["snapshot_timestamp_utc"]
        )
    )

    df["observation_time"] = pd.to_datetime(
        df["observation_time"],
        errors="coerce",
        utc=True,
    )

    df = df[
        df["observation_time"].notna()
    ].copy()

    return df


# ============================================================
# DEDUPLICATION
# ============================================================

def deduplicate_observations(
    df: pd.DataFrame,
) -> pd.DataFrame:

    """
    The same aircraft can appear in multiple airport FIDS
    responses during one snapshot.

    We do NOT want:

        Aircraft A @ KDFW
        Aircraft A @ KORD

    to become two trajectory points at the same time.

    Instead we keep one observation.

    Preference:
        1. valid position
        2. more populated fields
    """

    df["_field_count"] = (
        df.apply(
            count_non_null,
            axis=1,
        )
    )

    before = len(df)

    df = df.sort_values(
        [
            "aircraft_key",
            "observation_time",
            "_field_count",
        ],
        ascending=[
            True,
            True,
            False,
        ],
    )

    df = df.drop_duplicates(
        subset=[
            "aircraft_key",
            "observation_time",
        ],
        keep="first",
    )

    df = df.drop(
        columns=[
            "_field_count"
        ]
    )

    after = len(df)

    print(
        f"\nDuplicate observations removed: "
        f"{before - after:,}"
    )

    print(
        f"Position observations remaining: "
        f"{after:,}"
    )

    return df


# ============================================================
# TRAJECTORY GROUP
# ============================================================

def create_trajectory_group(
    df: pd.DataFrame,
) -> pd.DataFrame:

    """
    A flight number by itself is NOT a safe identity.

    We use:

        aircraft_key + flight_number

    Example:

        N12345 + AA123

    is separate from:

        N67890 + AA123
    """

    df["trajectory_base"] = (
        df["aircraft_key"].astype(str)
        + "|"
        + df["flight_key"].astype(str)
    )

    return df


# ============================================================
# SPLIT ON LARGE TIME GAPS
# ============================================================

def split_trajectories(
    df: pd.DataFrame,
) -> pd.DataFrame:

    df = df.sort_values(
        [
            "trajectory_base",
            "observation_time",
        ]
    ).copy()

    # Time difference from previous observation
    df["time_gap_minutes"] = (
        df.groupby(
            "trajectory_base"
        )["observation_time"]
        .diff()
        .dt.total_seconds()
        .div(60)
    )

    # First observation of every group starts a segment.
    #
    # A gap > 20 minutes also starts a new segment.

    new_segment = (
        df["time_gap_minutes"].isna()
        |
        (
            df["time_gap_minutes"]
            > MAX_GAP_MINUTES
        )
    )

    df["segment_number"] = (
        new_segment
        .groupby(
            df["trajectory_base"]
        )
        .cumsum()
    )

    # Human-readable trajectory ID.

    df["trajectory_id"] = (
        df["trajectory_base"]
        + "|segment_"
        + df["segment_number"]
        .astype(str)
    )

    # Point number within trajectory.

    df["point_number"] = (
        df.groupby(
            "trajectory_id"
        ).cumcount()
        + 1
    )

    # Elapsed time since trajectory start.

    trajectory_start = (
        df.groupby(
            "trajectory_id"
        )["observation_time"]
        .transform("min")
    )

    df["elapsed_minutes"] = (
        (
            df["observation_time"]
            - trajectory_start
        )
        .dt.total_seconds()
        / 60
    )

    return df


# ============================================================
# QUALITY
# ============================================================

def assign_quality(
    number_of_points: int,
) -> str:

    if number_of_points < 3:

        return "minimal"

    if number_of_points <= 4:

        return "short"

    if number_of_points <= 7:

        return "usable"

    if number_of_points <= 9:

        return "good"

    if number_of_points <= 12:

        return "very_good"

    return "excellent"


# ============================================================
# TRAJECTORY SUMMARY
# ============================================================

def build_summary(
    df: pd.DataFrame,
) -> pd.DataFrame:

    rows = []

    grouped = df.groupby(
        "trajectory_id",
        sort=False,
    )

    for trajectory_id, group in grouped:

        group = group.sort_values(
            "observation_time"
        )

        first = group.iloc[0]
        last = group.iloc[-1]

        point_count = len(group)

        duration_minutes = (
            (
                last["observation_time"]
                - first["observation_time"]
            )
            .total_seconds()
            / 60
        )

        max_gap = (
            group["time_gap_minutes"]
            .dropna()
            .max()
        )

        rows.append({
            "trajectory_id":
                trajectory_id,

            "aircraft_id":
                first["aircraft_key"],

            "mode_s":
                first.get(
                    "mode_s"
                ),

            "registration":
                first.get(
                    "registration"
                ),

            "flight_number":
                first.get(
                    "flight_number"
                ),

            "call_sign":
                first.get(
                    "call_sign"
                ),

            "departure_icao":
                first.get(
                    "departure_icao"
                ),

            "arrival_icao":
                first.get(
                    "arrival_icao"
                ),

            "start_time_utc":
                first["observation_time"],

            "end_time_utc":
                last["observation_time"],

            "point_count":
                point_count,

            "duration_minutes":
                round(
                    duration_minutes,
                    2,
                ),

            "max_gap_minutes":
                (
                    round(
                        max_gap,
                        2,
                    )
                    if pd.notna(max_gap)
                    else 0
                ),

            "start_latitude":
                first["latitude"],

            "start_longitude":
                first["longitude"],

            "end_latitude":
                last["latitude"],

            "end_longitude":
                last["longitude"],

            "airport_sources":
                "|".join(
                    sorted(
                        set(
                            group[
                                "airport_source"
                            ]
                            .dropna()
                            .astype(str)
                        )
                    )
                ),

            "quality":
                assign_quality(
                    point_count
                ),
        })

    return pd.DataFrame(
        rows
    )


# ============================================================
# MAIN
# ============================================================

def main() -> int:

    print("=" * 70)
    print(
        "Aircraft Trajectory Builder"
    )
    print("=" * 70)

    try:

        df = load_data()

        # ----------------------------------------------------
        # Clean
        # ----------------------------------------------------

        df = clean_identifiers(
            df
        )

        df = keep_valid_positions(
            df
        )

        df = create_timestamp(
            df
        )

        # ----------------------------------------------------
        # Remove same-aircraft same-time duplicates
        # ----------------------------------------------------

        df = deduplicate_observations(
            df
        )

        # ----------------------------------------------------
        # Create trajectory identity
        # ----------------------------------------------------

        df = create_trajectory_group(
            df
        )

        # ----------------------------------------------------
        # Split trajectories on large gaps
        # ----------------------------------------------------

        df = split_trajectories(
            df
        )

        # ----------------------------------------------------
        # Summary
        # ----------------------------------------------------

        summary = build_summary(
            df
        )

        # ----------------------------------------------------
        # Separate meaningful and minimal trajectories
        # ----------------------------------------------------

        meaningful_ids = set(
            summary.loc[
                summary["point_count"]
                >= MIN_TRAJECTORY_POINTS,
                "trajectory_id",
            ]
        )

        minimal_ids = set(
            summary.loc[
                summary["point_count"]
                < MIN_TRAJECTORY_POINTS,
                "trajectory_id",
            ]
        )

        meaningful_points = df[
            df["trajectory_id"].isin(
                meaningful_ids
            )
        ].copy()

        minimal_points = df[
            df["trajectory_id"].isin(
                minimal_ids
            )
        ].copy()

        meaningful_summary = summary[
            summary["trajectory_id"].isin(
                meaningful_ids
            )
        ].copy()

        minimal_summary = summary[
            summary["trajectory_id"].isin(
                minimal_ids
            )
        ].copy()

        # ----------------------------------------------------
        # Save trajectory points
        # ----------------------------------------------------

        # Remove internal processing columns.

        columns_to_remove = [
            "aircraft_key",
            "flight_key",
            "trajectory_base",
            "segment_number",
        ]

        meaningful_points = (
            meaningful_points.drop(
                columns=[
                    column
                    for column in columns_to_remove
                    if column in meaningful_points.columns
                ]
            )
        )

        meaningful_points.to_csv(
            TRAJECTORY_POINTS_FILE,
            index=False,
        )

        meaningful_summary.to_csv(
            TRAJECTORY_SUMMARY_FILE,
            index=False,
        )

        minimal_summary.to_csv(
            MINIMAL_TRAJECTORIES_FILE,
            index=False,
        )

        # ----------------------------------------------------
        # Statistics
        # ----------------------------------------------------

        print()
        print("=" * 70)
        print(
            "TRAJECTORY BUILD COMPLETE"
        )
        print("=" * 70)

        print(
            f"Position observations: "
            f"{len(df):,}"
        )

        print(
            f"Meaningful trajectories: "
            f"{len(meaningful_summary):,}"
        )

        print(
            f"Minimal trajectories: "
            f"{len(minimal_summary):,}"
        )

        print()

        if not meaningful_summary.empty:

            print(
                "Quality distribution:"
            )

            print(
                meaningful_summary[
                    "quality"
                ]
                .value_counts()
                .sort_index()
                .to_string()
            )

            print()

            print(
                "Point-count distribution:"
            )

            print(
                meaningful_summary[
                    "point_count"
                ]
                .value_counts()
                .sort_index()
                .to_string()
            )

        print()

        print(
            f"Trajectory points:"
            f"\n  {TRAJECTORY_POINTS_FILE}"
        )

        print(
            f"Trajectory summary:"
            f"\n  {TRAJECTORY_SUMMARY_FILE}"
        )

        print(
            f"Minimal trajectories:"
            f"\n  {MINIMAL_TRAJECTORIES_FILE}"
        )

        print("=" * 70)

        return 0

    except Exception as error:

        print(
            f"\nERROR: {error}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":

    raise SystemExit(
        main()
    )