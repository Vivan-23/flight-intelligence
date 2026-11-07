from pathlib import Path
import pandas as pd

INPUT = Path(
    r"C:\Users\vivan\OneDrive\Desktop\Projects\flight-intelligence\data\raw\aerodatabox\trajectories\20260817T180205Z\trajectory_observations.csv"
)

OUTPUT = INPUT.with_name(
    "trajectory_observations_fixed.csv"
)

HEADER = [
    "aircraft_id",
    "mode_s",
    "registration",
    "flight_number",
    "call_sign",
    "airline_name",
    "airline_iata",
    "airline_icao",
    "flight_status",
    "departure_icao",
    "arrival_icao",
    "departure_iata",
    "arrival_iata",
    "latitude",
    "longitude",
    "altitude",
    "speed",
    "heading",
    "reported_at_utc",
    "snapshot_timestamp_utc",
    "airport_source",
]

# The CSV was sorted with the header included as a normal row.
df = pd.read_csv(
    INPUT,
    header=None,
    low_memory=False,
)

print(f"Loaded rows including misplaced header: {len(df):,}")

# Find and remove the misplaced header row.
header_mask = (
    df[0].astype(str).eq("aircraft_id")
    &
    df[1].astype(str).eq("mode_s")
)

header_rows = df[header_mask]

if len(header_rows) != 1:
    raise RuntimeError(
        f"Expected exactly one misplaced header row, "
        f"found {len(header_rows)}"
    )

df = df.loc[~header_mask].copy()

# Apply the real header.
df.columns = HEADER

# Save corrected CSV.
df.to_csv(
    OUTPUT,
    index=False,
)

print(f"Removed misplaced header row.")
print(f"Data rows: {len(df):,}")
print(f"Saved corrected CSV:")
print(OUTPUT)