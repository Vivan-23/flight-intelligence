"""Collect aircraft trajectory observations from AeroDataBox.

Indian trajectory collection.

Airports:
    VABB - Mumbai
    VIDP - Delhi
    VOBL - Bengaluru
    VECC - Kolkata
    VOHS - Hyderabad
    VOMM - Chennai
    VOCI - Kochi
    VILK - Lucknow
    VAAH - Ahmedabad
    VEGT - Guwahati

Budget:
    6 snapshots × 10 airports = 60 requests
    2 API units per request = 120 API units

Snapshots:
    Approximately every 10 minutes.

Run from the project root:
    python scripts/Get_trajectories.py
"""

from __future__ import annotations

import csv
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import requests


# =========================================================
# PROJECT SETUP
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from config import get_aerodatabox_api_key  # noqa: E402


# =========================================================
# INDIAN AIRPORTS
# =========================================================

AIRPORT_ICAOS = [
    "VABB",  # Mumbai
    "VIDP",  # Delhi
    "VOBL",  # Bengaluru
    "VECC",  # Kolkata
    "VOHS",  # Hyderabad
    "VOMM",  # Chennai
    "VOCI",  # Kochi
    "VILK",  # Lucknow
    "VAAH",  # Ahmedabad
    "VEGT",  # Guwahati
]


# =========================================================
# COLLECTION SETTINGS
# =========================================================

NUMBER_OF_SNAPSHOTS = 6

INTERVAL_SECONDS = 10 * 60

API_UNITS_PER_REQUEST = 2

EXPECTED_API_UNITS = (
    NUMBER_OF_SNAPSHOTS
    * len(AIRPORT_ICAOS)
    * API_UNITS_PER_REQUEST
)


# =========================================================
# DIRECTORIES
# =========================================================

API_MARKET_BASE_URL = (
    "https://prod.api.market/api/v1/aedbx/aerodatabox"
)

RAW_DATA_DIR = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "aerodatabox"
    / "trajectories"
)


# =========================================================
# OUTPUT FILES
# =========================================================

OBSERVATIONS_FILENAME = "trajectory_observations.csv"

SUMMARY_FILENAME = "collection_summary.csv"


# =========================================================
# FLIGHT GROUPS
# =========================================================

# We intentionally use only actual departure/arrival
# records. Scheduled-only groups are not needed here.
FLIGHT_GROUPS = (
    "departures",
    "arrivals",
)


# =========================================================
# API REQUEST
# =========================================================

def fetch_airport_data(
    api_key: str,
    airport_icao: str,
) -> dict | list | None:

    url = (
        f"{API_MARKET_BASE_URL}"
        f"/flights/airports/icao/{airport_icao}"
    )

    response = requests.get(
        url,
        headers={
            "accept": "application/json",
            "x-api-market-key": api_key,
        },
        params={
            "withLocation": "true",
        },
        timeout=30,
    )

    # HTTP 204 = valid request, no content.
    if response.status_code == 204:

        print("    HTTP 204 — no data returned")

        return None

    response.raise_for_status()

    try:
        return response.json()

    except ValueError:

        print(
            f"    HTTP status: {response.status_code}"
        )

        print(
            f"    Content-Type: "
            f"{response.headers.get('Content-Type')}"
        )

        print(
            f"    Response body: "
            f"{response.text[:500]!r}"
        )

        raise


# =========================================================
# JSON HELPERS
# =========================================================

def get_flights(
    payload: dict | list | None,
) -> list[tuple[dict, str]]:
    """Return flights together with their movement type."""

    if not isinstance(payload, dict):
        return []

    flights: list[tuple[dict, str]] = []

    for group in FLIGHT_GROUPS:

        records = payload.get(group, [])

        if isinstance(records, list):

            for record in records:

                if isinstance(record, dict):

                    flights.append(
                        (record, group)
                    )

    return flights


def get_nested(
    record: dict,
    *keys: str,
):
    """Safely retrieve nested dictionary values."""

    value = record

    for key in keys:

        if not isinstance(value, dict):
            return None

        value = value.get(key)

    return value


def first_value(
    record: dict,
    *paths: tuple[str, ...],
):
    """Return first non-None value from candidate paths."""

    for path in paths:

        value = get_nested(
            record,
            *path,
        )

        if value is not None:
            return value

    return None


def clean_string(value):
    """Convert values to clean strings while preserving None."""

    if value is None:
        return None

    if isinstance(value, str):

        value = value.strip()

        return value if value else None

    return str(value).strip()


def to_float(value):

    if value is None:
        return None

    try:
        return float(value)

    except (TypeError, ValueError):
        return None


# =========================================================
# AIRCRAFT IDENTIFICATION
# =========================================================

def get_aircraft_identifiers(
    flight: dict,
) -> tuple[str | None, str | None]:

    aircraft = flight.get("aircraft")

    if not isinstance(aircraft, dict):
        aircraft = {}

    mode_s = first_value(
        aircraft,
        ("modeS",),
        ("mode_s",),
        ("modeS", "value"),
    )

    registration = first_value(
        aircraft,
        ("reg",),
        ("registration",),
    )

    mode_s = clean_string(mode_s)
    registration = clean_string(registration)

    if mode_s:
        mode_s = mode_s.upper()

    if registration:
        registration = registration.upper()

    return mode_s, registration


# =========================================================
# AIRPORT / ROUTE EXTRACTION
# =========================================================

def extract_route(
    flight: dict,
    movement_type: str,
    airport_source: str,
) -> tuple[
    str | None,
    str | None,
    str | None,
    str | None,
]:
    """Extract route from AeroDataBox movement.airport.

    For a queried airport VAAH:

        departures:
            VAAH -> movement.airport

        arrivals:
            movement.airport -> VAAH
    """

    movement = flight.get("movement")

    if not isinstance(movement, dict):
        return (
            None,
            None,
            None,
            None,
        )

    movement_airport = movement.get("airport")

    if not isinstance(movement_airport, dict):
        return (
            None,
            None,
            None,
            None,
        )

    movement_icao = clean_string(
        first_value(
            movement_airport,
            ("icao",),
            ("icaoCode",),
        )
    )

    movement_iata = clean_string(
        first_value(
            movement_airport,
            ("iata",),
            ("iataCode",),
        )
    )

    source_icao = clean_string(
        airport_source
    )

    # -----------------------------------------------------
    # DEPARTURE
    #
    # Queried airport -> movement airport
    # -----------------------------------------------------

    if movement_type == "departures":

        return (
            source_icao,
            movement_icao,
            None,
            movement_iata,
        )

    # -----------------------------------------------------
    # ARRIVAL
    #
    # Movement airport -> queried airport
    # -----------------------------------------------------

    if movement_type == "arrivals":

        return (
            movement_icao,
            source_icao,
            movement_iata,
            None,
        )

    return (
        None,
        None,
        None,
        None,
    )


# =========================================================
# SCHEDULED TIME
# =========================================================

def extract_scheduled_time(
    flight: dict,
) -> tuple[str | None, str | None]:

    movement = flight.get("movement")

    if not isinstance(movement, dict):
        return None, None

    scheduled_time = movement.get(
        "scheduledTime"
    )

    if not isinstance(scheduled_time, dict):
        return None, None

    return (
        clean_string(
            scheduled_time.get("utc")
        ),
        clean_string(
            scheduled_time.get("local")
        ),
    )


# =========================================================
# LOCATION EXTRACTION
# =========================================================

def extract_location(
    flight: dict,
) -> tuple[
    float | None,
    float | None,
    float | None,
    float | None,
    float | None,
    float | None,
    str | None,
]:

    location = flight.get("location")

    if not isinstance(location, dict):

        return (
            None,
            None,
            None,
            None,
            None,
            None,
            None,
        )

    # -----------------------------------------------------
    # LATITUDE
    # -----------------------------------------------------

    latitude = first_value(
        location,
        ("lat",),
        ("latitude",),
    )

    # -----------------------------------------------------
    # LONGITUDE
    # -----------------------------------------------------

    longitude = first_value(
        location,
        ("lon",),
        ("lng",),
        ("longitude",),
    )

    # -----------------------------------------------------
    # PRESSURE ALTITUDE
    #
    # AeroDataBox:
    #
    # location.pressureAltitude.feet
    # -----------------------------------------------------

    altitude_ft = first_value(
        location,
        ("pressureAltitude", "feet"),
        ("altitude", "feet"),
        ("altitude", "ft"),
        ("pressureAlt", "feet"),
    )

    if altitude_ft is None:

        altitude_ft = first_value(
            location,
            ("pressureAltFt",),
            ("altFt",),
        )

    # -----------------------------------------------------
    # GROUND SPEED
    # -----------------------------------------------------

    speed_kts = first_value(
        location,
        ("groundSpeed", "kt"),
        ("groundSpeed", "knots"),
        ("speed", "kt"),
        ("speed", "knots"),
    )

    if speed_kts is None:

        speed_kts = first_value(
            location,
            ("gsKt",),
            ("speedKt",),
        )

    # -----------------------------------------------------
    # TRUE TRACK / HEADING
    # -----------------------------------------------------

    heading_deg = first_value(
        location,
        ("trueTrack", "deg"),
        ("track", "deg"),
        ("heading", "deg"),
    )

    if heading_deg is None:

        heading_deg = first_value(
            location,
            ("trackDeg",),
            ("headingDeg",),
        )

    # -----------------------------------------------------
    # VERTICAL SPEED
    #
    # AeroDataBox:
    #
    # location.vsiFpm
    # -----------------------------------------------------

    vertical_speed_fpm = first_value(
        location,
        ("vsiFpm",),
        ("verticalSpeedFpm",),
    )

    # -----------------------------------------------------
    # POSITION TIMESTAMP
    # -----------------------------------------------------

    reported_at = first_value(
        location,
        ("reportedAt",),
        ("reportedAtUtc",),
        ("timestamp",),
    )

    return (
        to_float(latitude),
        to_float(longitude),
        to_float(altitude_ft),
        to_float(speed_kts),
        to_float(heading_deg),
        to_float(vertical_speed_fpm),
        clean_string(reported_at),
    )


# =========================================================
# EXTRACT ONE OBSERVATION
# =========================================================

def extract_observation(
    flight: dict,
    movement_type: str,
    airport_icao: str,
    snapshot_timestamp: str,
) -> dict | None:

    # -----------------------------------------------------
    # Aircraft identity
    # -----------------------------------------------------

    mode_s, registration = (
        get_aircraft_identifiers(flight)
    )

    aircraft_id = (
        mode_s
        or registration
    )

    # A trajectory observation requires an aircraft
    # identifier so it can be grouped across snapshots.
    if not aircraft_id:
        return None

    # -----------------------------------------------------
    # Location
    # -----------------------------------------------------

    (
        latitude,
        longitude,
        altitude_ft,
        speed_kts,
        heading_deg,
        vertical_speed_fpm,
        reported_at,
    ) = extract_location(flight)

    # -----------------------------------------------------
    # Flight information
    # -----------------------------------------------------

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

    airline_name = clean_string(
        first_value(
            flight,
            ("airline", "name"),
        )
    )

    airline_iata = clean_string(
        first_value(
            flight,
            ("airline", "iata"),
        )
    )

    airline_icao = clean_string(
        first_value(
            flight,
            ("airline", "icao"),
        )
    )

    flight_status = clean_string(
        flight.get("status")
    )

    # -----------------------------------------------------
    # Route
    # -----------------------------------------------------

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

    # -----------------------------------------------------
    # Scheduled movement time
    # -----------------------------------------------------

    (
        scheduled_movement_time_utc,
        scheduled_movement_time_local,
    ) = extract_scheduled_time(flight)

    # -----------------------------------------------------
    # Observation timestamp
    # -----------------------------------------------------

    observation_timestamp = (
        reported_at
        or snapshot_timestamp
    )

    # -----------------------------------------------------
    # Normalized observation
    # -----------------------------------------------------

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

        "scheduled_movement_time_utc": (
            scheduled_movement_time_utc
        ),

        "scheduled_movement_time_local": (
            scheduled_movement_time_local
        ),

        "latitude": latitude,

        "longitude": longitude,

        "altitude_ft": altitude_ft,

        "speed_kts": speed_kts,

        "heading_deg": heading_deg,

        "vertical_speed_fpm": (
            vertical_speed_fpm
        ),

        "reported_at_utc": observation_timestamp,

        "snapshot_timestamp_utc": (
            snapshot_timestamp
        ),

        "airport_source": airport_icao,
    }


# =========================================================
# CSV COLUMNS
# =========================================================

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

    "speed_kts",

    "heading_deg",

    "vertical_speed_fpm",

    "reported_at_utc",

    "snapshot_timestamp_utc",

    "airport_source",
]


# =========================================================
# CSV WRITER
# =========================================================

def append_observations(
    csv_path: Path,
    observations: list[dict],
) -> None:

    if not observations:
        return

    file_exists = csv_path.exists()

    with csv_path.open(
        "a",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=OBSERVATION_COLUMNS,
            extrasaction="ignore",
        )

        if not file_exists:
            writer.writeheader()

        writer.writerows(observations)


# =========================================================
# RAW JSON
# =========================================================

def save_raw_payload(
    directory: Path,
    airport_icao: str,
    payload: dict | list,
) -> Path:

    output_path = (
        directory
        / f"{airport_icao}.json"
    )

    output_path.write_text(
        json.dumps(
            payload,
            indent=2,
        ),
        encoding="utf-8",
    )

    return output_path


# =========================================================
# MAIN
# =========================================================

def main() -> int:

    # -----------------------------------------------------
    # Validate
    # -----------------------------------------------------

    if len(AIRPORT_ICAOS) != 10:

        print(
            "ERROR: Exactly 10 airports are required."
        )

        return 1

    # -----------------------------------------------------
    # API key
    # -----------------------------------------------------

    api_key = get_aerodatabox_api_key()

    if not api_key:

        print(
            "Missing AeroDataBox key. "
            "Add AERODATABOX_API_KEY to .env.",
            file=sys.stderr,
        )

        return 1

    # -----------------------------------------------------
    # Experiment timestamp
    # -----------------------------------------------------

    experiment_timestamp = (
        datetime.now(UTC)
        .strftime("%Y%m%dT%H%M%SZ")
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

    total_requests = (
        NUMBER_OF_SNAPSHOTS
        * len(AIRPORT_ICAOS)
    )

    print("=" * 70)
    print("AeroDataBox INDIAN TRAJECTORY COLLECTION")
    print("=" * 70)

    print(
        f"Airports:             "
        f"{len(AIRPORT_ICAOS)}"
    )

    print(
        f"Snapshots:            "
        f"{NUMBER_OF_SNAPSHOTS}"
    )

    print(
        f"Requests:             "
        f"{total_requests}"
    )

    print(
        f"Expected API units:   "
        f"{EXPECTED_API_UNITS}"
    )

    print(
        f"Interval:             "
        f"{INTERVAL_SECONDS // 60} minutes"
    )

    print(
        "Safety buffer:        "
        "4 requests / 8 units"
    )

    print()
    print("Airports:")

    for airport in AIRPORT_ICAOS:

        print(
            f"  - {airport}"
        )

    print()
    print(
        f"Raw data: "
        f"{experiment_directory}"
    )

    print("=" * 70)

    # -----------------------------------------------------
    # Counters
    # -----------------------------------------------------

    requests_attempted = 0
    requests_successful = 0
    requests_no_data = 0
    requests_failed = 0

    total_observations = 0
    total_position_observations = 0

    summary_rows = []

    # -----------------------------------------------------
    # SNAPSHOT LOOP
    # -----------------------------------------------------

    for snapshot_number in range(
        1,
        NUMBER_OF_SNAPSHOTS + 1,
    ):

        snapshot_timestamp = (
            datetime.now(UTC)
            .strftime("%Y%m%dT%H%M%SZ")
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
            f"Time: {snapshot_timestamp}"
        )

        print("=" * 70)

        snapshot_observations = 0
        snapshot_positions = 0

        # -------------------------------------------------
        # AIRPORT LOOP
        # -------------------------------------------------

        for airport_index, airport_icao in enumerate(
            AIRPORT_ICAOS,
            start=1,
        ):

            requests_attempted += 1

            print(
                f"\n[{airport_index}/"
                f"{len(AIRPORT_ICAOS)}] "
                f"{airport_icao}"
            )

            try:

                payload = fetch_airport_data(
                    api_key,
                    airport_icao,
                )

                # -----------------------------------------
                # 204
                # -----------------------------------------

                if payload is None:

                    requests_no_data += 1

                    summary_rows.append({
                        "snapshot": snapshot_number,
                        "timestamp_utc": (
                            snapshot_timestamp
                        ),
                        "airport": airport_icao,
                        "status": "no_data",
                        "flight_records": 0,
                        "position_observations": 0,
                    })

                    continue

                # -----------------------------------------
                # Raw JSON
                # -----------------------------------------

                save_raw_payload(
                    snapshot_directory,
                    airport_icao,
                    payload,
                )

                requests_successful += 1

                # -----------------------------------------
                # Flights
                # -----------------------------------------

                flights = get_flights(payload)

                observations = []

                for flight, movement_type in flights:

                    observation = extract_observation(
                        flight,
                        movement_type,
                        airport_icao,
                        snapshot_timestamp,
                    )

                    if observation is not None:

                        observations.append(
                            observation
                        )

                # -----------------------------------------
                # Save observations
                # -----------------------------------------

                append_observations(
                    observations_path,
                    observations,
                )

                # -----------------------------------------
                # Position count
                # -----------------------------------------

                position_observations = sum(
                    observation["latitude"] is not None
                    and observation["longitude"] is not None
                    for observation in observations
                )

                snapshot_observations += (
                    len(observations)
                )

                snapshot_positions += (
                    position_observations
                )

                total_observations += (
                    len(observations)
                )

                total_position_observations += (
                    position_observations
                )

                # -----------------------------------------
                # Summary
                # -----------------------------------------

                summary_rows.append({
                    "snapshot": snapshot_number,
                    "timestamp_utc": (
                        snapshot_timestamp
                    ),
                    "airport": airport_icao,
                    "status": "success",
                    "flight_records": len(flights),
                    "position_observations": (
                        position_observations
                    ),
                })

                print(
                    f"  ✓ Flights: "
                    f"{len(flights)}"
                )

                print(
                    f"    Observations: "
                    f"{len(observations)}"
                )

                print(
                    f"    With position: "
                    f"{position_observations}"
                )

            except requests.RequestException as error:

                requests_failed += 1

                print(
                    f"  ✗ Request failed: "
                    f"{error}"
                )

                summary_rows.append({
                    "snapshot": snapshot_number,
                    "timestamp_utc": (
                        snapshot_timestamp
                    ),
                    "airport": airport_icao,
                    "status": "request_failed",
                    "flight_records": 0,
                    "position_observations": 0,
                })

            except ValueError as error:

                requests_failed += 1

                print(
                    f"  ✗ Invalid JSON: "
                    f"{error}"
                )

                summary_rows.append({
                    "snapshot": snapshot_number,
                    "timestamp_utc": (
                        snapshot_timestamp
                    ),
                    "airport": airport_icao,
                    "status": "invalid_json",
                    "flight_records": 0,
                    "position_observations": 0,
                })

        # -------------------------------------------------
        # SNAPSHOT SUMMARY
        # -------------------------------------------------

        print()

        print(
            f"Snapshot {snapshot_number} "
            f"complete."
        )

        print(
            f"Observations: "
            f"{snapshot_observations}"
        )

        print(
            f"With position: "
            f"{snapshot_positions}"
        )

        print(
            f"Requests attempted: "
            f"{requests_attempted}/"
            f"{total_requests}"
        )

        # -------------------------------------------------
        # WAIT
        # -------------------------------------------------

        if snapshot_number < NUMBER_OF_SNAPSHOTS:

            print()

            print(
                f"Waiting "
                f"{INTERVAL_SECONDS // 60} "
                f"minutes..."
            )

            time.sleep(
                INTERVAL_SECONDS
            )

    # =====================================================
    # SAVE SUMMARY
    # =====================================================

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
        writer.writerows(summary_rows)

    # =====================================================
    # UNIQUE AIRCRAFT
    # =====================================================

    unique_aircraft = set()

    if observations_path.exists():

        with observations_path.open(
            "r",
            newline="",
            encoding="utf-8",
        ) as file:

            reader = csv.DictReader(file)

            for row in reader:

                aircraft_id = row.get(
                    "aircraft_id"
                )

                if aircraft_id:

                    unique_aircraft.add(
                        aircraft_id
                    )

    # =====================================================
    # FINAL SUMMARY
    # =====================================================

    print()
    print("=" * 70)
    print("TRAJECTORY COLLECTION COMPLETE")
    print("=" * 70)

    print(
        f"Requests attempted: "
        f"{requests_attempted}"
    )

    print(
        f"Successful:          "
        f"{requests_successful}"
    )

    print(
        f"No data (204):       "
        f"{requests_no_data}"
    )

    print(
        f"Failed:              "
        f"{requests_failed}"
    )

    print(
        f"Observations:        "
        f"{total_observations}"
    )

    print(
        f"Position observations:"
        f" {total_position_observations}"
    )

    print(
        f"Unique aircraft:     "
        f"{len(unique_aircraft)}"
    )

    print()

    print(
        f"Raw data: "
        f"{experiment_directory}"
    )

    print(
        f"Observations CSV: "
        f"{observations_path}"
    )

    print(
        f"Summary CSV: "
        f"{summary_path}"
    )

    print("=" * 70)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())