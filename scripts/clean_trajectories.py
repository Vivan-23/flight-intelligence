from pathlib import Path
import pandas as pd
import numpy as np


# ============================================================
# CONFIG
# ============================================================

INPUT = Path(
    "C:\\Users\\vivan\\OneDrive\\Desktop\\Projects\\flight-intelligence\\data\\processed\\trajectory_points.csv"
)

OUTPUT_DIR = INPUT.parent

CLEAN_OUTPUT = OUTPUT_DIR / "trajectory_points_clean.csv"
SUMMARY_OUTPUT = OUTPUT_DIR / "trajectory_summary.csv"
REMOVED_OUTPUT = OUTPUT_DIR / "trajectory_duplicates_removed.csv"


# ============================================================
# HELPERS
# ============================================================

def clean_text(df):
    text_columns = [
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
        "terminal",
        "data_quality",
        "altitude_source",
        "airport_source",
        "trajectory_id",
        "physical_trajectory_id",
        "snapshot_name",
    ]

    for col in text_columns:
        if col in df.columns:
            df[col] = (
                df[col]
                .astype("string")
                .str.strip()
                .replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
            )

    return df


def quality_score(row):
    """
    Higher = better observation.

    We prefer observations containing:
      - position
      - altitude
      - speed
      - heading
      - vertical speed
      - aircraft identity
      - flight identity
    """

    score = 0

    important_numeric = [
        "latitude",
        "longitude",
        "altitude_ft",
        "ground_speed_kt",
        "heading_deg",
    ]

    for col in important_numeric:
        if pd.notna(row.get(col)):
            score += 2

    if pd.notna(row.get("vertical_speed_fpm")):
        score += 1

    identity_columns = [
        "aircraft_id",
        "registration",
        "flight_number",
        "call_sign",
        "departure_icao",
        "arrival_icao",
    ]

    for col in identity_columns:
        if pd.notna(row.get(col)):
            score += 1

    # Prefer actual reported altitude over fallback when otherwise equal
    altitude_source = str(row.get("altitude_source", "")).lower()

    if altitude_source == "altitude":
        score += 3
    elif altitude_source == "pressure_altitude":
        score += 2
    elif "fallback" in altitude_source:
        score += 0

    return score


# ============================================================
# LOAD
# ============================================================

print("=" * 70)
print("TRAJECTORY CSV CLEANER")
print("=" * 70)

if not INPUT.exists():
    raise FileNotFoundError(f"Input CSV not found:\n{INPUT}")

df = pd.read_csv(INPUT, low_memory=False)

print(f"\nInput rows: {len(df):,}")
print(f"Input columns: {len(df.columns)}")

df = clean_text(df)


# ============================================================
# TIMESTAMP NORMALIZATION
# ============================================================

time_columns = [
    "reported_at_utc",
    "observation_time",
    "snapshot_timestamp_utc",
    "scheduled_time_utc",
    "revised_time_utc",
    "runway_time_utc",
]

for col in time_columns:
    if col in df.columns:
        df[col] = pd.to_datetime(
            df[col],
            errors="coerce",
            utc=True
        )


# ============================================================
# NUMERIC NORMALIZATION
# ============================================================

numeric_columns = [
    "latitude",
    "longitude",
    "altitude_ft",
    "pressure_altitude_ft",
    "ground_speed_kt",
    "heading_deg",
    "vertical_speed_fpm",
]

for col in numeric_columns:
    if col in df.columns:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )


# ============================================================
# TRAJECTORY ID
# ============================================================

# Prefer the already-created physical trajectory identifier.
#
# physical_trajectory_id currently represents:
# aircraft + departure + arrival
#
# We retain trajectory_id separately because flight-number /
# codeshare identity matters for downstream analysis.

if "physical_trajectory_id" not in df.columns:
    df["physical_trajectory_id"] = (
        df["aircraft_id"].fillna("UNKNOWN")
        + "|"
        + df["departure_icao"].fillna("UNKNOWN")
        + "|"
        + df["arrival_icao"].fillna("UNKNOWN")
    )


# ============================================================
# FLIGHT ID
# ============================================================

# Flight-level identity.
#
# This keeps flight number separate from the physical aircraft
# trajectory so codeshares aren't silently destroyed.

df["flight_key"] = (
    df["aircraft_id"].fillna("UNKNOWN")
    + "|"
    + df["flight_number"].fillna(
        df["call_sign"].fillna("UNKNOWN")
    )
    + "|"
    + df["departure_icao"].fillna("UNKNOWN")
    + "|"
    + df["arrival_icao"].fillna("UNKNOWN")
)


# ============================================================
# OBSERVATION QUALITY
# ============================================================

df["_quality_score"] = df.apply(
    quality_score,
    axis=1
)


# ============================================================
# EXACT DUPLICATES
# ============================================================

before_exact = len(df)

df = df.drop_duplicates()

exact_removed = before_exact - len(df)

print(f"Exact duplicate rows removed: {exact_removed:,}")


# ============================================================
# COLLAPSE SAME OBSERVATION
# ============================================================

"""
Important:

If the same physical aircraft/route is returned from multiple
airport queries, we don't want this:

    KDFW query -> aircraft at 19:24
    KORD query -> same aircraft at 19:24

to become two trajectory points.

However, we DO NOT collapse observations simply because the
aircraft and route are identical.

The observation time + position must also match.

This preserves genuine movement.
"""

dedup_keys = [
    "physical_trajectory_id",
    "observation_time",
    "latitude",
    "longitude",
]

dedup_keys = [
    col for col in dedup_keys
    if col in df.columns
]

before = len(df)

# Sort so the best observation survives.
df = df.sort_values(
    dedup_keys + ["_quality_score"],
    ascending=[True] * len(dedup_keys) + [False]
)

df = df.drop_duplicates(
    subset=dedup_keys,
    keep="first"
)

position_duplicates_removed = before - len(df)

print(
    "Same physical observation duplicates removed: "
    f"{position_duplicates_removed:,}"
)


# ============================================================
# REMOVE IMPOSSIBLE POSITIONS
# ============================================================

before = len(df)

invalid_position = (
    df["latitude"].notna()
    & (
        (df["latitude"] < -90)
        | (df["latitude"] > 90)
    )
) | (
    df["longitude"].notna()
    & (
        (df["longitude"] < -180)
        | (df["longitude"] > 180)
    )
)

df = df.loc[~invalid_position].copy()

invalid_removed = before - len(df)

print(f"Invalid coordinates removed: {invalid_removed:,}")


# ============================================================
# SORT
# ============================================================

df = df.sort_values(
    [
        "flight_key",
        "physical_trajectory_id",
        "observation_time",
        "snapshot_index",
    ],
    na_position="last"
).reset_index(drop=True)


# ============================================================
# RECALCULATE TRAJECTORY POINT NUMBERS
# ============================================================

df["point_number"] = (
    df.groupby("physical_trajectory_id")
      .cumcount()
      + 1
)


# ============================================================
# RECALCULATE TIME GAPS
# ============================================================

df["time_gap_minutes"] = (
    df.groupby("physical_trajectory_id")["observation_time"]
      .diff()
      .dt.total_seconds()
      / 60
)


df["elapsed_minutes"] = (
    df.groupby("physical_trajectory_id")["observation_time"]
      .transform(
          lambda x:
          (x - x.min()).dt.total_seconds() / 60
      )
)


# First point has zero elapsed time.
df.loc[
    df["point_number"] == 1,
    "time_gap_minutes"
] = np.nan


# ============================================================
# TRAJECTORY SUMMARY
# ============================================================

groups = []

for trajectory_id, g in df.groupby(
    "physical_trajectory_id",
    sort=False
):

    g = g.sort_values("observation_time")

    first = g.iloc[0]
    last = g.iloc[-1]

    groups.append({
        "physical_trajectory_id": trajectory_id,

        "aircraft_id": first.get("aircraft_id"),
        "registration": first.get("registration"),

        "flight_number": first.get("flight_number"),
        "call_sign": first.get("call_sign"),

        "airline_name": first.get("airline_name"),
        "airline_iata": first.get("airline_iata"),
        "airline_icao": first.get("airline_icao"),

        "departure_icao": first.get("departure_icao"),
        "arrival_icao": first.get("arrival_icao"),

        "aircraft_model": first.get("aircraft_model"),

        "first_observation_utc": first.get(
            "observation_time"
        ),

        "last_observation_utc": last.get(
            "observation_time"
        ),

        "number_of_points": len(g),

        "duration_minutes": (
            (
                last["observation_time"]
                - first["observation_time"]
            ).total_seconds() / 60
            if pd.notna(first["observation_time"])
            and pd.notna(last["observation_time"])
            else np.nan
        ),

        "start_latitude": first.get("latitude"),
        "start_longitude": first.get("longitude"),

        "end_latitude": last.get("latitude"),
        "end_longitude": last.get("longitude"),

        "start_altitude_ft": first.get("altitude_ft"),
        "max_altitude_ft": g["altitude_ft"].max(),

        "start_speed_kt": first.get(
            "ground_speed_kt"
        ),

        "max_speed_kt": g["ground_speed_kt"].max(),

        "status_first": first.get("flight_status"),
        "status_last": last.get("flight_status"),

        "flight_direction": first.get(
            "flight_direction"
        ),
    })


summary = pd.DataFrame(groups)


# ============================================================
# REMOVE INTERNAL COLUMN
# ============================================================

df = df.drop(columns=["_quality_score"], errors="ignore")


# ============================================================
# SAVE
# ============================================================

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True
)

df.to_csv(
    CLEAN_OUTPUT,
    index=False
)

summary.to_csv(
    SUMMARY_OUTPUT,
    index=False
)


# ============================================================
# REPORT
# ============================================================

print("\n" + "=" * 70)
print("CLEANING COMPLETE")
print("=" * 70)

print(f"\nClean rows:       {len(df):,}")
print(f"Trajectories:     {df['physical_trajectory_id'].nunique():,}")

print(
    f"Trajectories ≥ 3 points: "
    f"{(summary['number_of_points'] >= 3).sum():,}"
)

print(
    f"Trajectories ≥ 5 points: "
    f"{(summary['number_of_points'] >= 5).sum():,}"
)

print(
    f"Trajectories ≥ 8 points: "
    f"{(summary['number_of_points'] >= 8).sum():,}"
)

print(
    f"Trajectories ≥ 10 points: "
    f"{(summary['number_of_points'] >= 10).sum():,}"
)

print("\nOutputs:")

print(CLEAN_OUTPUT)
print(SUMMARY_OUTPUT)

print("\nNo API calls were made.")