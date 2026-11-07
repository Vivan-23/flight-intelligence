"""
Build rich trajectory_points.csv from EXISTING AeroDataBox JSON snapshots.

IMPORTANT:
- NO network/API calls.
- Reads only local AeroDataBox JSON files.
- Works for the international snapshots as well as Indian snapshots.
- Produces a normalized telemetry dataset suitable for merging with:
    Indian AeroDataBox data
    International AeroDataBox data
    AirLabs
    AviationStack
    FlightAware

Expected layout:

data/raw/aerodatabox/trajectories/
    20260817T180205Z/
        snapshot_01_20260817T180205Z/
            KDFW.json
            KORD.json
            ...
        snapshot_02_20260817T181218Z/
            ...
        ...

Run:

python scripts/build_trajectory_points_from_snapshots.py

Or:

python scripts/build_trajectory_points_from_snapshots.py ^
    --input data/raw/aerodatabox/trajectories/20260817T180205Z ^
    --output data/processed/international_trajectory_points.csv
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import pandas as pd


# ============================================================
# SNAPSHOT DIRECTORY PATTERN
# ============================================================

SNAPSHOT_RE = re.compile(
    r"snapshot_(?P<index>\d+)_(?P<timestamp>\d{8}T\d{6}Z)$",
    re.IGNORECASE,
)


# ============================================================
# ONLY REAL MOVEMENTS
# ============================================================

GROUP_DIRECTION = {
    "arrivals": "arrival",
    "departures": "departure",
}


# ============================================================
# FINAL OUTPUT SCHEMA
#
# IMPORTANT:
# Keep this schema compatible with the Indian trajectory data.
# ============================================================

OUTPUT_COLUMNS = [

    # --------------------------------------------------------
    # Identity
    # --------------------------------------------------------

    "aircraft_id",
    "mode_s",
    "registration",

    "flight_number",
    "call_sign",

    # --------------------------------------------------------
    # Airline
    # --------------------------------------------------------

    "airline_name",
    "airline_iata",
    "airline_icao",

    # --------------------------------------------------------
    # Flight
    # --------------------------------------------------------

    "flight_status",
    "flight_direction",

    "codeshare_status",
    "is_cargo",

    # --------------------------------------------------------
    # Route
    # --------------------------------------------------------

    "departure_icao",
    "arrival_icao",

    "departure_iata",
    "arrival_iata",

    "departure_name",
    "arrival_name",

    # --------------------------------------------------------
    # Aircraft
    # --------------------------------------------------------

    "aircraft_model",
    "aircraft_type",

    # --------------------------------------------------------
    # Movement metadata
    # --------------------------------------------------------

    "terminal",

    "scheduled_time_utc",
    "scheduled_time_local",

    "revised_time_utc",
    "revised_time_local",

    "runway_time_utc",
    "runway_time_local",

    "data_quality",

    # --------------------------------------------------------
    # Telemetry
    # --------------------------------------------------------

    "latitude",
    "longitude",

    "altitude_ft",
    "altitude_source",

    "pressure_altitude_ft",

    "ground_speed_kt",

    "heading_deg",

    "vertical_speed_fpm",

    # --------------------------------------------------------
    # Observation time
    # --------------------------------------------------------

    "reported_at_utc",

    "observation_time",

    # --------------------------------------------------------
    # Snapshot provenance
    # --------------------------------------------------------

    "snapshot_timestamp_utc",
    "snapshot_index",
    "snapshot_name",

    "airport_source",

    "source_provider",

    # --------------------------------------------------------
    # Trajectory identity
    # --------------------------------------------------------

    "trajectory_id",
    "physical_trajectory_id",

    # --------------------------------------------------------
    # Trajectory features
    # --------------------------------------------------------

    "point_number",
    "time_gap_minutes",
    "elapsed_minutes",

    # --------------------------------------------------------
    # Quality
    # --------------------------------------------------------

    "telemetry_completeness",
    "data_completeness_score",
]


# ============================================================
# GENERIC HELPERS
# ============================================================

def clean_string(value):

    if value is None:
        return None

    if isinstance(value, str):
        value = value.strip()
        return value if value else None

    return str(value).strip()


def first_non_null(*values):

    for value in values:

        if value is not None and value != "":
            return value

    return None


def nested_value(obj, *keys):

    current = obj

    for key in keys:

        if not isinstance(current, dict):
            return None

        current = current.get(key)

    return current


def first_value(obj, *paths):

    for path in paths:

        value = nested_value(
            obj,
            *path,
        )

        if value is not None:
            return value

    return None


def numeric(obj, *keys):

    value = nested_value(
        obj,
        *keys,
    )

    if value is None:
        return None

    try:
        return float(value)

    except (TypeError, ValueError):
        return None


# ============================================================
# SNAPSHOT METADATA
# ============================================================

def parse_snapshot_metadata(snapshot_dir: Path):

    match = SNAPSHOT_RE.fullmatch(
        snapshot_dir.name
    )

    if not match:
        return None, None

    return (
        int(match.group("index")),
        match.group("timestamp"),
    )


# ============================================================
# SNAPSHOT DISCOVERY
# ============================================================

def get_run_root(input_path: Path) -> Path:

    input_path = input_path.resolve()

    if not input_path.exists():

        raise FileNotFoundError(
            f"Input path does not exist:\n{input_path}"
        )

    # Single directory containing JSON files.
    if any(input_path.glob("*.json")):

        return input_path

    # Normal experiment directory.
    snapshot_dirs = [
        p
        for p in input_path.iterdir()
        if p.is_dir()
        and p.name.lower().startswith("snapshot_")
    ]

    if snapshot_dirs:

        return input_path

    raise FileNotFoundError(
        "No JSON files or snapshot_* directories found under:\n"
        f"{input_path}"
    )


def discover_json_files(run_root: Path):

    return sorted(
        p
        for p in run_root.rglob("*.json")
        if p.is_file()
        and not p.name.startswith(".")
    )


def infer_snapshot_dir(
    json_path: Path,
    run_root: Path,
):

    for parent in [
        json_path.parent,
        *json_path.parents,
    ]:

        if parent.name.lower().startswith(
            "snapshot_"
        ):

            return parent

        if parent == run_root:
            break

    return json_path.parent


# ============================================================
# AIRPORT EXTRACTION
# ============================================================

def airport_info(
    airport: dict | None,
):

    if not isinstance(airport, dict):

        return {
            "icao": None,
            "iata": None,
            "name": None,
        }

    return {
        "icao": clean_string(
            first_non_null(
                airport.get("icao"),
                airport.get("icaoCode"),
            )
        ),

        "iata": clean_string(
            first_non_null(
                airport.get("iata"),
                airport.get("iataCode"),
            )
        ),

        "name": clean_string(
            airport.get("name")
        ),
    }


# ============================================================
# MOVEMENT TIMES
# ============================================================

def movement_time(
    movement: dict,
    key: str,
):

    obj = movement.get(key)

    if not isinstance(obj, dict):
        return None, None

    return (
        clean_string(obj.get("utc")),
        clean_string(obj.get("local")),
    )


def flatten_quality(
    movement: dict,
):

    quality = movement.get("quality")

    if not isinstance(quality, list):
        return None

    values = [
        clean_string(x)
        for x in quality
        if x is not None
    ]

    values = [
        x
        for x in values
        if x
    ]

    return "|".join(values) if values else None


# ============================================================
# AIRCRAFT
# ============================================================

def extract_aircraft(
    flight: dict,
):

    aircraft = flight.get("aircraft")

    if not isinstance(aircraft, dict):
        aircraft = {}

    mode_s = first_non_null(
        aircraft.get("modeS"),
        aircraft.get("mode_s"),
    )

    registration = first_non_null(
        aircraft.get("reg"),
        aircraft.get("registration"),
    )

    model = first_non_null(
        aircraft.get("model"),
        aircraft.get("modelName"),
        aircraft.get("type"),
    )

    aircraft_type = first_non_null(
        aircraft.get("type"),
        aircraft.get("iataType"),
        aircraft.get("icaoType"),
    )

    return {
        "mode_s": clean_string(mode_s),
        "registration": clean_string(registration),
        "aircraft_model": clean_string(model),
        "aircraft_type": clean_string(aircraft_type),
    }


# ============================================================
# TELEMETRY
# ============================================================

def extract_telemetry(
    location: dict | None,
):

    if not isinstance(location, dict):

        return {
            "latitude": None,
            "longitude": None,
            "altitude_ft": None,
            "altitude_source": None,
            "pressure_altitude_ft": None,
            "ground_speed_kt": None,
            "heading_deg": None,
            "vertical_speed_fpm": None,
            "reported_at_utc": None,
        }

    # --------------------------------------------------------
    # Coordinates
    # --------------------------------------------------------

    latitude = first_value(
        location,
        ("lat",),
        ("latitude",),
    )

    longitude = first_value(
        location,
        ("lon",),
        ("lng",),
        ("longitude",),
    )

    # --------------------------------------------------------
    # Altitude
    # --------------------------------------------------------

    regular_altitude = first_non_null(

        numeric(
            location,
            "altitude",
            "feet",
        ),

        numeric(
            location,
            "altitude",
            "ft",
        ),
    )

    pressure_altitude = first_non_null(

        numeric(
            location,
            "pressureAltitude",
            "feet",
        ),

        numeric(
            location,
            "pressureAltitude",
            "ft",
        ),

        numeric(
            location,
            "pressureAltFt",
        ),
    )

    # AeroDataBox sometimes reports ground-level altitude as 0.
    # Pressure altitude is therefore retained separately and used
    # as fallback when regular altitude is absent/non-positive.

    if (
        regular_altitude is not None
        and regular_altitude > 0
    ):

        altitude_ft = regular_altitude
        altitude_source = "altitude"

    elif pressure_altitude is not None:

        altitude_ft = pressure_altitude
        altitude_source = "pressure_altitude"

    else:

        altitude_ft = None
        altitude_source = None

    # --------------------------------------------------------
    # Ground speed
    # --------------------------------------------------------

    ground_speed = first_non_null(

        numeric(
            location,
            "groundSpeed",
            "kt",
        ),

        numeric(
            location,
            "groundSpeed",
            "knots",
        ),

        numeric(
            location,
            "speed",
            "kt",
        ),

        numeric(
            location,
            "gsKt",
        ),

        numeric(
            location,
            "speedKt",
        ),
    )

    # --------------------------------------------------------
    # Track / heading
    # --------------------------------------------------------

    heading = first_non_null(

        numeric(
            location,
            "trueTrack",
            "deg",
        ),

        numeric(
            location,
            "track",
            "deg",
        ),

        numeric(
            location,
            "heading",
            "deg",
        ),

        numeric(
            location,
            "trackDeg",
        ),

        numeric(
            location,
            "headingDeg",
        ),
    )

    # --------------------------------------------------------
    # Vertical speed
    # --------------------------------------------------------

    vertical_speed = first_non_null(

        numeric(
            location,
            "vsiFpm",
        ),

        numeric(
            location,
            "verticalSpeed",
            "fpm",
        ),

        numeric(
            location,
            "verticalSpeedFpm",
        ),

        numeric(
            location,
            "verticalSpeed",
        ),
    )

    # --------------------------------------------------------
    # Reported timestamp
    # --------------------------------------------------------

    reported_at = first_non_null(

        location.get("reportedAtUtc"),

        location.get("reportedAt"),

        location.get("timestamp"),
    )

    def to_float(value):

        if value is None:
            return None

        try:
            return float(value)

        except (TypeError, ValueError):
            return None

    return {

        "latitude": to_float(latitude),

        "longitude": to_float(longitude),

        "altitude_ft": altitude_ft,

        "altitude_source": altitude_source,

        "pressure_altitude_ft":
            pressure_altitude,

        "ground_speed_kt":
            ground_speed,

        "heading_deg":
            heading,

        "vertical_speed_fpm":
            vertical_speed,

        "reported_at_utc":
            clean_string(reported_at),
    }


# ============================================================
# TELEMETRY QUALITY
# ============================================================

def telemetry_quality(
    telemetry: dict,
):

    fields = [
        "latitude",
        "longitude",
        "altitude_ft",
        "ground_speed_kt",
        "heading_deg",
        "vertical_speed_fpm",
        "reported_at_utc",
    ]

    present = sum(
        telemetry.get(field) is not None
        for field in fields
    )

    total = len(fields)

    score = round(
        present / total,
        3,
    )

    if present == total:
        quality = "complete"

    elif present >= 5:
        quality = "high"

    elif present >= 3:
        quality = "medium"

    elif present >= 2:
        quality = "low"

    else:
        quality = "minimal"

    return quality, score


# ============================================================
# PARSE ONE JSON
# ============================================================

def parse_json_file(
    json_path: Path,
    run_root: Path,
    counters: Counter,
):

    try:

        with json_path.open(
            "r",
            encoding="utf-8",
        ) as handle:

            payload = json.load(handle)

    except (
        OSError,
        json.JSONDecodeError,
    ) as exc:

        counters["invalid_json_files"] += 1

        print(
            f"[WARN] Could not read "
            f"{json_path}: {exc}"
        )

        return []

    if not isinstance(payload, dict):

        counters["non_dict_payloads"] += 1

        return []

    snapshot_dir = infer_snapshot_dir(
        json_path,
        run_root,
    )

    (
        snapshot_index,
        snapshot_timestamp,
    ) = parse_snapshot_metadata(
        snapshot_dir
    )

    airport_source = (
        json_path.stem.upper()
    )

    rows = []

    # ========================================================
    # REAL ARRIVALS + DEPARTURES ONLY
    # ========================================================

    for group_name, direction in GROUP_DIRECTION.items():

        records = payload.get(
            group_name,
            [],
        )

        if not isinstance(records, list):
            continue

        for flight in records:

            counters[
                "flight_records_seen"
            ] += 1

            if not isinstance(
                flight,
                dict,
            ):

                counters[
                    "invalid_flight_records"
                ] += 1

                continue

            # ------------------------------------------------
            # REAL POSITION REQUIRED
            # ------------------------------------------------

            location = flight.get(
                "location"
            )

            if not isinstance(
                location,
                dict,
            ):

                counters[
                    "records_without_location"
                ] += 1

                continue

            # ------------------------------------------------
            # MOVEMENT
            # ------------------------------------------------

            movement = (
                flight.get("movement")
                or {}
            )

            if not isinstance(
                movement,
                dict,
            ):

                movement = {}

            movement_airport = (
                movement.get("airport")
                or {}
            )

            if not isinstance(
                movement_airport,
                dict,
            ):

                movement_airport = {}

            movement_airport_info = (
                airport_info(
                    movement_airport
                )
            )

            # ------------------------------------------------
            # SOURCE AIRPORT
            #
            # The queried airport is known from filename.
            # The movement airport gives us the other endpoint.
            # ------------------------------------------------

            source_airport = {
                "icao": airport_source,
                "iata": None,
                "name": None,
            }

            if direction == "departure":

                departure_airport = (
                    source_airport
                )

                arrival_airport = (
                    movement_airport_info
                )

            else:

                departure_airport = (
                    movement_airport_info
                )

                arrival_airport = (
                    source_airport
                )

            # ------------------------------------------------
            # AIRCRAFT
            # ------------------------------------------------

            aircraft_data = extract_aircraft(
                flight
            )

            mode_s = aircraft_data[
                "mode_s"
            ]

            registration = (
                aircraft_data[
                    "registration"
                ]
            )

            # ------------------------------------------------
            # FLIGHT IDENTITY
            # ------------------------------------------------

            flight_number = clean_string(
                flight.get("number")
            )

            call_sign = clean_string(
                first_non_null(
                    flight.get("callSign"),
                    flight.get("callsign"),
                )
            )

            aircraft_id = first_non_null(
                mode_s,
                registration,
                call_sign,
                flight_number,
            )

            if not aircraft_id:

                counters[
                    "records_without_identity"
                ] += 1

                continue

            # ------------------------------------------------
            # AIRLINE
            # ------------------------------------------------

            airline = (
                flight.get("airline")
                or {}
            )

            if not isinstance(
                airline,
                dict,
            ):

                airline = {}

            airline_name = clean_string(
                airline.get("name")
            )

            airline_iata = clean_string(
                airline.get("iata")
            )

            airline_icao = clean_string(
                airline.get("icao")
            )

            # ------------------------------------------------
            # ROUTE
            # ------------------------------------------------

            departure_icao = (
                departure_airport[
                    "icao"
                ]
            )

            arrival_icao = (
                arrival_airport[
                    "icao"
                ]
            )

            departure_iata = (
                departure_airport[
                    "iata"
                ]
            )

            arrival_iata = (
                arrival_airport[
                    "iata"
                ]
            )

            departure_name = (
                departure_airport[
                    "name"
                ]
            )

            arrival_name = (
                arrival_airport[
                    "name"
                ]
            )

            # ------------------------------------------------
            # MOVEMENT TIMES
            # ------------------------------------------------

            (
                scheduled_utc,
                scheduled_local,
            ) = movement_time(
                movement,
                "scheduledTime",
            )

            (
                revised_utc,
                revised_local,
            ) = movement_time(
                movement,
                "revisedTime",
            )

            (
                runway_utc,
                runway_local,
            ) = movement_time(
                movement,
                "runwayTime",
            )

            # ------------------------------------------------
            # TELEMETRY
            # ------------------------------------------------

            telemetry = extract_telemetry(
                location
            )

            observation_time = first_non_null(
                telemetry[
                    "reported_at_utc"
                ],

                snapshot_timestamp,
            )

            (
                quality,
                completeness_score,
            ) = telemetry_quality(
                telemetry
            )

            # ------------------------------------------------
            # TRAJECTORY IDS
            #
            # trajectory_id:
            # physical aircraft + flight + route
            #
            # physical trajectory:
            # aircraft + route
            # ------------------------------------------------

            route_key = "|".join(
                str(x)
                for x in (
                    departure_icao,
                    arrival_icao,
                )
                if x
            )

            trajectory_id = "|".join(
                str(x)
                for x in (
                    aircraft_id,
                    flight_number,
                    route_key,
                )
                if x
            )

            physical_trajectory_id = "|".join(
                str(x)
                for x in (
                    aircraft_id,
                    route_key,
                )
                if x
            )

            # ------------------------------------------------
            # ROW
            # ------------------------------------------------

            row = {

                "aircraft_id":
                    aircraft_id,

                "mode_s":
                    mode_s,

                "registration":
                    registration,

                "flight_number":
                    flight_number,

                "call_sign":
                    call_sign,

                "airline_name":
                    airline_name,

                "airline_iata":
                    airline_iata,

                "airline_icao":
                    airline_icao,

                "flight_status":
                    clean_string(
                        flight.get("status")
                    ),

                "flight_direction":
                    direction,

                "codeshare_status":
                    clean_string(
                        flight.get(
                            "codeshareStatus"
                        )
                    ),

                "is_cargo":
                    flight.get(
                        "isCargo"
                    ),

                "departure_icao":
                    departure_icao,

                "arrival_icao":
                    arrival_icao,

                "departure_iata":
                    departure_iata,

                "arrival_iata":
                    arrival_iata,

                "departure_name":
                    departure_name,

                "arrival_name":
                    arrival_name,

                "aircraft_model":
                    aircraft_data[
                        "aircraft_model"
                    ],

                "aircraft_type":
                    aircraft_data[
                        "aircraft_type"
                    ],

                "terminal":
                    clean_string(
                        movement.get(
                            "terminal"
                        )
                    ),

                "scheduled_time_utc":
                    scheduled_utc,

                "scheduled_time_local":
                    scheduled_local,

                "revised_time_utc":
                    revised_utc,

                "revised_time_local":
                    revised_local,

                "runway_time_utc":
                    runway_utc,

                "runway_time_local":
                    runway_local,

                "data_quality":
                    flatten_quality(
                        movement
                    ),

                **telemetry,

                "observation_time":
                    observation_time,

                "snapshot_timestamp_utc":
                    snapshot_timestamp,

                "snapshot_index":
                    snapshot_index,

                "snapshot_name":
                    snapshot_dir.name,

                "airport_source":
                    airport_source,

                "source_provider":
                    "aerodatabox",

                "trajectory_id":
                    trajectory_id,

                "physical_trajectory_id":
                    physical_trajectory_id,

                "telemetry_completeness":
                    quality,

                "data_completeness_score":
                    completeness_score,
            }

            rows.append(row)

    counters[
        "telemetry_rows_before_dedup"
    ] += len(rows)

    return rows


# ============================================================
# DEDUPLICATION
# ============================================================

def deduplicate_observations(
    df: pd.DataFrame,
):

    if df.empty:
        return df

    # Strongest available identity.
    identity = (
        df["mode_s"]
        .fillna("")
        .replace("", pd.NA)
        .fillna(
            df["registration"]
        )
        .fillna(
            df["call_sign"]
        )
        .fillna("")
    )

    dedup_key = pd.DataFrame(
        {

            "identity":
                identity,

            "flight_number":
                df["flight_number"]
                .fillna(""),

            "departure_icao":
                df["departure_icao"]
                .fillna(""),

            "arrival_icao":
                df["arrival_icao"]
                .fillna(""),

            "reported_at_utc":
                df["reported_at_utc"]
                .fillna(""),

            "latitude":
                df["latitude"]
                .fillna(""),

            "longitude":
                df["longitude"]
                .fillna(""),

            "altitude_ft":
                df["altitude_ft"]
                .fillna(""),
        },

        index=df.index,
    )

    duplicated = (
        dedup_key
        .duplicated(
            keep="first"
        )
    )

    return df.loc[
        ~duplicated
    ].copy()


# ============================================================
# TRAJECTORY FEATURES
# ============================================================

def add_trajectory_features(
    df: pd.DataFrame,
):

    if df.empty:
        return df

    # --------------------------------------------------------
    # Parse timestamps
    # --------------------------------------------------------

    for column in [
        "observation_time",
        "reported_at_utc",
        "snapshot_timestamp_utc",
    ]:

        df[column] = pd.to_datetime(
            df[column],
            utc=True,
            errors="coerce",
        )

    # --------------------------------------------------------
    # IMPORTANT:
    #
    # Sort by trajectory identity FIRST,
    # then time.
    #
    # This prevents all instances of the same flight number
    # from being mixed together.
    # --------------------------------------------------------

    df = df.sort_values(
        by=[
            "flight_number",
            "trajectory_id",
            "observation_time",
            "snapshot_timestamp_utc",
        ],
        na_position="last",
    ).reset_index(
        drop=True
    )

    grouped = df.groupby(
        "trajectory_id",
        dropna=False,
        sort=False,
    )

    # --------------------------------------------------------
    # Point number
    # --------------------------------------------------------

    df["point_number"] = (
        grouped.cumcount() + 1
    )

    # --------------------------------------------------------
    # Time gap
    # --------------------------------------------------------

    previous_time = (
        grouped[
            "observation_time"
        ].shift(1)
    )

    gap = (
        df["observation_time"]
        - previous_time
    ).dt.total_seconds() / 60.0

    # Negative gaps indicate bad ordering/data.
    gap = gap.where(
        gap >= 0
    )

    df["time_gap_minutes"] = (
        gap.round(3)
    )

    # --------------------------------------------------------
    # Elapsed time
    # --------------------------------------------------------

    first_time = (
        grouped[
            "observation_time"
        ].transform("min")
    )

    elapsed = (
        df["observation_time"]
        - first_time
    ).dt.total_seconds() / 60.0

    elapsed = elapsed.where(
        elapsed >= 0
    )

    df["elapsed_minutes"] = (
        elapsed.round(3)
    )

    return df


# ============================================================
# VALIDATION
# ============================================================

def validate_dataframe(
    df: pd.DataFrame,
):

    if df.empty:

        return {
            "rows": 0,
            "unique_flights": 0,
            "unique_trajectories": 0,
            "missing_coordinates": 0,
            "missing_route": 0,
            "complete_telemetry": 0,
        }

    return {

        "rows":
            len(df),

        "unique_flights":
            int(
                df[
                    "flight_number"
                ].nunique(
                    dropna=True
                )
            ),

        "unique_trajectories":
            int(
                df[
                    "trajectory_id"
                ].nunique(
                    dropna=True
                )
            ),

        "missing_coordinates":
            int(
                df[
                    [
                        "latitude",
                        "longitude",
                    ]
                ]
                .isna()
                .any(
                    axis=1
                )
                .sum()
            ),

        "missing_route":
            int(
                df[
                    [
                        "departure_icao",
                        "arrival_icao",
                    ]
                ]
                .isna()
                .any(
                    axis=1
                )
                .sum()
            ),

        "complete_telemetry":
            int(
                (
                    df[
                        "telemetry_completeness"
                    ]
                    == "complete"
                ).sum()
            ),
    }


# ============================================================
# BUILD
# ============================================================

def build(
    input_path: Path,
    output_path: Path,
):

    run_root = get_run_root(
        input_path
    )

    json_files = discover_json_files(
        run_root
    )

    if not json_files:

        raise FileNotFoundError(
            f"No JSON snapshot files found under:\n"
            f"{run_root}"
        )

    counters = Counter()

    all_rows = []

    print("=" * 72)
    print(
        "BUILD INTERNATIONAL TRAJECTORY "
        "POINTS FROM LOCAL JSON"
    )
    print("=" * 72)

    print(
        f"Input directory : {run_root}"
    )

    print(
        f"JSON files      : {len(json_files)}"
    )

    print(
        "Network/API calls: NONE"
    )

    print()

    # --------------------------------------------------------
    # Parse
    # --------------------------------------------------------

    for json_path in json_files:

        rows = parse_json_file(
            json_path,
            run_root,
            counters,
        )

        all_rows.extend(
            rows
        )

    if not all_rows:

        raise RuntimeError(
            "No telemetry observations found."
            "\n\n"
            "The JSON files may contain flight records "
            "without location data."
        )

    df = pd.DataFrame(
        all_rows
    )

    # --------------------------------------------------------
    # Deduplicate
    # --------------------------------------------------------

    before = len(df)

    df = deduplicate_observations(
        df
    )

    counters[
        "duplicate_observations_removed"
    ] = (
        before - len(df)
    )

    # --------------------------------------------------------
    # Trajectory calculations
    # --------------------------------------------------------

    df = add_trajectory_features(
        df
    )

    # --------------------------------------------------------
    # Stable schema
    # --------------------------------------------------------

    for column in OUTPUT_COLUMNS:

        if column not in df.columns:

            df[column] = None

    df = df[
        OUTPUT_COLUMNS
    ]

    # --------------------------------------------------------
    # Force identity fields to strings
    # --------------------------------------------------------

    string_columns = [

        "aircraft_id",
        "mode_s",
        "registration",

        "flight_number",
        "call_sign",

        "airline_name",
        "airline_iata",
        "airline_icao",

        "departure_icao",
        "arrival_icao",

        "departure_iata",
        "arrival_iata",

        "departure_name",
        "arrival_name",

        "trajectory_id",
        "physical_trajectory_id",

        "snapshot_name",
        "airport_source",
        "source_provider",
    ]

    for column in string_columns:

        df[column] = (
            df[column]
            .astype("string")
        )

    # --------------------------------------------------------
    # Timestamp formatting
    # --------------------------------------------------------

    timestamp_columns = [

        "reported_at_utc",

        "observation_time",

        "snapshot_timestamp_utc",

    ]

    for column in timestamp_columns:

        df[column] = df[
            column
        ].apply(

            lambda x:

                x.isoformat()
                .replace(
                    "+00:00",
                    "Z",
                )

                if pd.notna(x)

                else ""
        )

    # --------------------------------------------------------
    # Blank missing values
    # --------------------------------------------------------

    df = df.where(
        pd.notna(df),
        "",
    )

    # --------------------------------------------------------
    # Write
    # --------------------------------------------------------

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    df.to_csv(
        output_path,
        index=False,
        encoding="utf-8",
        lineterminator="\n",
    )

    # --------------------------------------------------------
    # Metrics
    # --------------------------------------------------------

    metrics = validate_dataframe(
        df.replace(
            "",
            pd.NA,
        )
    )

    print()
    print("=" * 72)
    print("QUALITY SUMMARY")
    print("=" * 72)

    print(
        f"JSON files read              : "
        f"{len(json_files)}"
    )

    print(
        f"Flight records seen          : "
        f"{counters['flight_records_seen']}"
    )

    print(
        f"Records without location     : "
        f"{counters['records_without_location']}"
    )

    print(
        f"Records without identity     : "
        f"{counters['records_without_identity']}"
    )

    print(
        f"Telemetry rows before dedup  : "
        f"{counters['telemetry_rows_before_dedup']}"
    )

    print(
        f"Duplicates removed           : "
        f"{counters['duplicate_observations_removed']}"
    )

    print(
        f"Final trajectory points      : "
        f"{metrics['rows']}"
    )

    print(
        f"Unique flight numbers        : "
        f"{metrics['unique_flights']}"
    )

    print(
        f"Unique trajectories           : "
        f"{metrics['unique_trajectories']}"
    )

    print(
        f"Missing coordinates          : "
        f"{metrics['missing_coordinates']}"
    )

    print(
        f"Missing route endpoint        : "
        f"{metrics['missing_route']}"
    )

    print(
        f"Complete telemetry rows      : "
        f"{metrics['complete_telemetry']}"
    )

    print()

    print(
        f"Output: {output_path}"
    )

    print("=" * 72)

    return df


# ============================================================
# CLI
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Build normalized international "
            "trajectory points from local "
            "AeroDataBox JSON snapshots."
        )
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=Path(
            "data/raw/aerodatabox/"
            "trajectories/20260817T180205Z"
        ),
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "data/processed/"
            "international_trajectory_points.csv"
        ),
    )

    args = parser.parse_args()

    build(
        args.input,
        args.output,
    )

    return 0


if __name__ == "__main__":

    raise SystemExit(
        main()
    )