"""
FINAL AeroDataBox trajectory collection.

Uses the remaining ~86 AeroDataBox API units.

Budget:
    8 airports
    5 snapshots
    40 requests
    2 API units/request
    = 80 API units

Snapshots are approximately 10 minutes apart.

IMPORTANT:
- Creates a NEW experiment directory.
- Does NOT overwrite previous trajectory data.
- Saves raw JSON for every airport/snapshot.
- Saves trajectory_observations.csv.
- Uses only actual arrivals/departures.
"""

from __future__ import annotations

import csv
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import requests


# ============================================================
# PROJECT SETUP
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from config import get_aerodatabox_api_key, get_aerodatabox_base_url


# ============================================================
# AIRPORTS
# ============================================================

# Prioritize the busiest/most useful airports from the
# existing Indian trajectory collection.

AIRPORT_ICAOS = [
    "VABB",  # Mumbai
    "VIDP",  # Delhi
    "VOBL",  # Bengaluru
    "VECC",  # Kolkata
    "VOHS",  # Hyderabad
    "VOMM",  # Chennai
    "VOCI",  # Kochi
    "VAAH",  # Ahmedabad
]


# ============================================================
# COLLECTION SETTINGS
# ============================================================

NUMBER_OF_SNAPSHOTS = 5

INTERVAL_SECONDS = 10 * 60

API_UNITS_PER_REQUEST = 2

EXPECTED_REQUESTS = (
    NUMBER_OF_SNAPSHOTS
    * len(AIRPORT_ICAOS)
)

EXPECTED_API_UNITS = (
    EXPECTED_REQUESTS
    * API_UNITS_PER_REQUEST
)


# ============================================================
# API
# ============================================================

API_URL = f"{get_aerodatabox_base_url()}/flights/airports/icao"


# ============================================================
# OUTPUT
# ============================================================

RAW_DATA_DIR = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "aerodatabox"
    / "trajectories"
)


OBSERVATIONS_FILENAME = (
    "trajectory_observations.csv"
)

SUMMARY_FILENAME = (
    "collection_summary.csv"
)


# ============================================================
# FLIGHT GROUPS
# ============================================================

# DO NOT include scheduled-only flights.
#
# We need actual movement records containing live
# position information.

FLIGHT_GROUPS = (
    "departures",
    "arrivals",
)


# ============================================================
# HELPERS
# ============================================================

def clean_string(value):

    if value is None:
        return ""

    value = str(value).strip()

    if value.lower() in {
        "",
        "none",
        "null",
        "nan",
    }:
        return ""

    return value


def get_nested(
    record,
    *keys,
):

    value = record

    for key in keys:

        if not isinstance(value, dict):
            return None

        value = value.get(key)

    return value


def first_value(
    record,
    *paths,
):

    for path in paths:

        value = get_nested(
            record,
            *path,
        )

        if value not in (
            None,
            "",
        ):
            return value

    return None


# ============================================================
# AIRCRAFT IDENTIFICATION
# ============================================================

def get_aircraft_identifiers(
    flight,
):

    aircraft = flight.get(
        "aircraft"
    )

    if not isinstance(
        aircraft,
        dict,
    ):
        aircraft = {}

    mode_s = first_value(
        aircraft,
        ("modeS",),
        ("mode_s",),
    )

    registration = first_value(
        aircraft,
        ("reg",),
        ("registration",),
    )

    mode_s = clean_string(
        mode_s
    ).upper()

    registration = clean_string(
        registration
    ).upper()

    return (
        mode_s or None,
        registration or None,
    )


# ============================================================
# LOCATION
# ============================================================

def extract_location(flight):

    location = flight.get("location")

    if not isinstance(location, dict):
        return (
            None,  # latitude
            None,  # longitude
            None,  # altitude_ft
            None,  # pressure_altitude_ft
            None,  # speed_kts
            None,  # heading_deg
            None,  # vertical_speed_fpm
            None,  # reported_at
        )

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

    altitude = first_value(
        location,
        ("altitude", "feet"),
        ("altitude_ft",),
        ("altitudeFeet",),
    )

    pressure_altitude = first_value(
        location,
        ("pressureAltitude", "feet"),
        ("pressureAltitudeFeet",),
    )

    speed = first_value(
        location,
        ("groundSpeed", "kt"),
        ("groundSpeed",),
        ("speed",),
        ("speedKts",),
    )

    heading = first_value(
        location,
        ("trueTrack",),
        ("heading",),
    )

    vertical_speed = first_value(
        location,
        ("vsiFpm",),
        ("verticalSpeed",),
        ("verticalSpeedFpm",),
    )

    reported_at = first_value(
        location,
        ("reportedAtUtc",),
        ("reported_at_utc",),
    )

    return (
        latitude,
        longitude,
        altitude,
        pressure_altitude,
        speed,
        heading,
        vertical_speed,
        reported_at,
    )

# ============================================================
# ROUTE
# ============================================================

def extract_route(
    flight,
    movement_type,
    airport_icao,
):

    movement = flight.get(
        "movement"
    )

    if not isinstance(
        movement,
        dict,
    ):
        movement = {}

    airport = movement.get(
        "airport"
    )

    if not isinstance(
        airport,
        dict,
    ):
        airport = {}

    movement_icao = clean_string(
        first_value(
            airport,
            ("icao",),
        )
    ).upper()

    movement_iata = clean_string(
        first_value(
            airport,
            ("iata",),
        )
    ).upper()

    airport_icao = airport_icao.upper()

    if movement_type == "departure":

        departure_icao = airport_icao
        arrival_icao = movement_icao

        departure_iata = ""
        arrival_iata = movement_iata

    else:

        departure_icao = movement_icao
        arrival_icao = airport_icao

        departure_iata = movement_iata
        arrival_iata = ""

    return (
        departure_icao,
        arrival_icao,
        departure_iata,
        arrival_iata,
    )


# ============================================================
# FLIGHTS
# ============================================================

def get_flights(
    payload,
):

    if not isinstance(
        payload,
        dict,
    ):
        return []

    flights = []

    for group in FLIGHT_GROUPS:

        records = payload.get(
            group,
            [],
        )

        if not isinstance(
            records,
            list,
        ):
            continue

        movement_type = (
            "departure"
            if group == "departures"
            else "arrival"
        )

        for flight in records:

            if isinstance(
                flight,
                dict,
            ):
                flights.append(
                    (
                        flight,
                        movement_type,
                    )
                )

    return flights


# ============================================================
# OBSERVATION EXTRACTION
# ============================================================

def extract_observation(
    flight,
    movement_type,
    airport_icao,
    snapshot_timestamp,
):

    mode_s, registration = (
        get_aircraft_identifiers(
            flight
        )
    )

    aircraft_id = (
        mode_s
        or registration
    )

    # Without aircraft identity we cannot
    # reliably connect this point to another snapshot.

    if not aircraft_id:
        return None

    (
        latitude,
        longitude,
        altitude_ft,
        pressure_altitude_ft,
        speed_kts,
        heading_deg,
        vertical_speed_fpm,
        reported_at,
    ) = extract_location(flight)

    reported_at = None

    # Position is essential for trajectory ML.

    if latitude is None or longitude is None:
        return None

    flight_number = clean_string(
        flight.get("number")
    )

    call_sign = clean_string(
        first_value(
            flight,
            ("callSign",),
            ("callsign",),
        )
    )

    airline = flight.get(
        "airline"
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

    flight_status = clean_string(
        flight.get("status")
    )

    (
        departure_icao,
        arrival_icao,
        departure_iata,
        arrival_iata,
    ) = extract_route(
        flight,
        movement_type,
        airport_icao,
    )

    movement = flight.get(
        "movement"
    )

    if not isinstance(
        movement,
        dict,
    ):
        movement = {}

    scheduled = movement.get(
        "scheduledTime"
    )

    if not isinstance(
        scheduled,
        dict,
    ):
        scheduled = {}

    scheduled_utc = clean_string(
        scheduled.get("utc")
    )

    scheduled_local = clean_string(
        scheduled.get("local")
    )

    observation_time = (
        clean_string(reported_at)
        or snapshot_timestamp
    )

    return {

        "aircraft_id": aircraft_id,

        "mode_s": mode_s,

        "registration": registration,

        "flight_number": flight_number,

        "call_sign": call_sign,

        "airline_name": airline_name,

        "airline_iata": airline_iata,

        "airline_icao": airline_icao,

        "flight_status": flight_status,

        "movement_type": movement_type,

        "departure_icao": departure_icao,

        "arrival_icao": arrival_icao,

        "departure_iata": departure_iata,

        "arrival_iata": arrival_iata,

        "scheduled_movement_time_utc":
            scheduled_utc,

        "scheduled_movement_time_local":
            scheduled_local,

        "latitude": latitude,

        "longitude": longitude,

        "altitude_ft": altitude_ft,

        "pressure_altitude_ft":
            pressure_altitude_ft,

        "speed_kts": speed_kts,

        "heading_deg": heading_deg,

        "vertical_speed_fpm":
            vertical_speed_fpm,

        "reported_at_utc":
            observation_time,

        "snapshot_timestamp_utc":
            snapshot_timestamp,

        "airport_source":
            airport_icao,
    }


# ============================================================
# CSV
# ============================================================

OBSERVATION_COLUMNS = [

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
    "pressure_altitude_ft",

    "speed_kts",
    "heading_deg",
    "vertical_speed_fpm",

    "reported_at_utc",
    "snapshot_timestamp_utc",

    "airport_source",
]


def append_observations(
    path,
    observations,
):

    if not observations:
        return

    exists = path.exists()

    with path.open(
        "a",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=OBSERVATION_COLUMNS,
            extrasaction="ignore",
        )

        if not exists:
            writer.writeheader()

        writer.writerows(
            observations
        )


# ============================================================
# API REQUEST
# ============================================================

def fetch_airport_data(
    api_key,
    airport_icao,
):

    url = (
        f"{API_URL}"
        f"/{airport_icao}"
    )

    response = requests.get(

        url,

        headers={
            "accept":
                "application/json",

            "x-api-market-key":
                api_key,
        },

        params={
            "withLocation":
                "true",
        },

        timeout=45,
    )

    if response.status_code == 204:

        return None

    response.raise_for_status()

    return response.json()


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 70)

    print(
        "FINAL AERODATABOX TRAJECTORY COLLECTION"
    )

    print("=" * 70)

    print(
        f"Airports: {len(AIRPORT_ICAOS)}"
    )

    print(
        f"Snapshots: {NUMBER_OF_SNAPSHOTS}"
    )

    print(
        f"Requests: {EXPECTED_REQUESTS}"
    )

    print(
        f"Expected API units: "
        f"{EXPECTED_API_UNITS}"
    )

    print(
        "Interval: 10 minutes"
    )

    print()

    api_key = (
        get_aerodatabox_api_key()
    )

    if not api_key:

        print(
            "ERROR: Missing "
            "AERODATABOX_API_KEY"
        )

        return 1

    # New isolated experiment.

    experiment_timestamp = (
        datetime.now(UTC)
        .strftime(
            "%Y%m%dT%H%M%SZ"
        )
    )

    experiment_directory = (
        RAW_DATA_DIR
        / experiment_timestamp
    )

    experiment_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    observations_path = (
        experiment_directory
        / OBSERVATIONS_FILENAME
    )

    summary_path = (
        experiment_directory
        / SUMMARY_FILENAME
    )

    summary_rows = []

    requests_attempted = 0

    requests_successful = 0

    requests_failed = 0

    requests_no_data = 0

    total_observations = 0

    total_positions = 0

    # ========================================================
    # SNAPSHOTS
    # ========================================================

    for snapshot_number in range(
        1,
        NUMBER_OF_SNAPSHOTS + 1,
    ):

        snapshot_timestamp = (
            datetime.now(UTC)
            .strftime(
                "%Y%m%dT%H%M%SZ"
            )
        )

        snapshot_directory = (
            experiment_directory
            / (
                f"snapshot_"
                f"{snapshot_number:02d}_"
                f"{snapshot_timestamp}"
            )
        )

        snapshot_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        print()
        print("=" * 70)

        print(
            f"SNAPSHOT "
            f"{snapshot_number}/"
            f"{NUMBER_OF_SNAPSHOTS}"
        )

        print(
            f"UTC: "
            f"{snapshot_timestamp}"
        )

        print("=" * 70)

        snapshot_positions = 0

        # ====================================================
        # AIRPORTS
        # ====================================================

        for airport_number, airport_icao in enumerate(
            AIRPORT_ICAOS,
            start=1,
        ):

            requests_attempted += 1
            position_count = 0

            print(
                f"\n["
                f"{requests_attempted}/"
                f"{EXPECTED_REQUESTS}"
                f"] "
                f"{airport_icao}"
            )

            try:

                payload = fetch_airport_data(
                    api_key,
                    airport_icao,
                )

                if payload is None:

                    requests_no_data += 1

                    print(
                        "  NO DATA (204)"
                    )

                    summary_rows.append({

                        "snapshot":
                            snapshot_number,

                        "timestamp_utc":
                            snapshot_timestamp,

                        "airport":
                            airport_icao,

                        "status":
                            "no_data",

                        "flight_records":
                            0,

                        "position_observations":
                            0,
                    })

                    continue

                # Save raw response.

                json_path = (
                    snapshot_directory
                    / f"{airport_icao}.json"
                )

                json_path.write_text(

                    json.dumps(
                        payload,
                        indent=2,
                    ),

                    encoding="utf-8",
                )

                requests_successful += 1

                flights = get_flights(
                    payload
                )

                observations = []

                for (
                    flight,
                    movement_type,
                ) in flights:

                    observation = (
                        extract_observation(
                            flight,
                            movement_type,
                            airport_icao,
                            snapshot_timestamp,
                        )
                    )

                    if observation is not None:

                        observations.append(
                            observation
                        )

                append_observations(
                    observations_path,
                    observations,
                )

                position_count = (
                    len(observations)
                )

                snapshot_positions += (
                    position_count
                )

                total_observations += (
                    len(observations)
                )

                total_positions += (
                    position_count
                )

                print(
                    f"  flights: "
                    f"{len(flights)}"
                )

                print(
                    f"  trajectory points: "
                    f"{len(observations)}"
                )

                summary_rows.append({

                    "snapshot":
                        snapshot_number,

                    "timestamp_utc":
                        snapshot_timestamp,

                    "airport":
                        airport_icao,

                    "status":
                        "success",

                    "flight_records":
                        len(flights),

                    "position_observations":
                        position_count,
                })

            except Exception as error:

                requests_failed += 1

                print(
                    f"  ERROR: {error}"
                )

                summary_rows.append({
    "snapshot": snapshot_number,
    "timestamp_utc": snapshot_timestamp,
    "airport": airport_icao,
    "status": "success",
    "flight_records": len(flights),
    "position_observations": position_count,
})

        print()

        print(
            f"Snapshot {snapshot_number} "
            f"complete."
        )

        print(
            f"Position observations: "
            f"{snapshot_positions}"
        )

        print(
            f"Requests used: "
            f"{requests_attempted}/"
            f"{EXPECTED_REQUESTS}"
        )

        # ====================================================
        # WAIT
        # ====================================================

        if (
            snapshot_number
            < NUMBER_OF_SNAPSHOTS
        ):

            print()

            print(
                "Waiting 10 minutes "
                "for the next snapshot..."
            )

            time.sleep(
                INTERVAL_SECONDS
            )

    # ========================================================
    # SUMMARY
    # ========================================================

    with summary_path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(

            file,

            fieldnames=[
                "snapshot",
                "timestamp_utc",
                "airport",
                "status",
                "flight_records",
                "position_observations",
            ],
        )

        writer.writeheader()

        writer.writerows(
            summary_rows
        )

    # ========================================================
    # FINAL
    # ========================================================

    print()
    print("=" * 70)

    print(
        "FINAL COLLECTION COMPLETE"
    )

    print("=" * 70)

    print(
        f"Requests attempted: "
        f"{requests_attempted}"
    )

    print(
        f"Successful: "
        f"{requests_successful}"
    )

    print(
        f"No data: "
        f"{requests_no_data}"
    )

    print(
        f"Failed: "
        f"{requests_failed}"
    )

    print(
        f"Trajectory observations: "
        f"{total_observations}"
    )

    print(
        f"Position observations: "
        f"{total_positions}"
    )

    print()

    print(
        f"Raw experiment:"
    )

    print(
        experiment_directory
    )

    print()

    print(
        f"Observations CSV:"
    )

    print(
        observations_path
    )

    print()

    print(
        "API units used:"
        f" ~{requests_successful * 2}"
    )

    print("=" * 70)

    return 0


if __name__ == "__main__":

    raise SystemExit(
        main()
    )
