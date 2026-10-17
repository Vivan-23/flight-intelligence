"""Run a 20-call AeroDataBox airport discovery experiment.

10 airports × 2 snapshots = 20 API calls.

The two snapshots are taken approximately 10 minutes apart.

Run from the project root with:
    python scripts/Discover_airports.py
"""

from __future__ import annotations

import csv
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import requests

# ---------------------------------------------------------
# Project setup
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config import get_aerodatabox_api_key  # noqa: E402


# ---------------------------------------------------------
# Discovery airports
# ---------------------------------------------------------

AIRPORT_ICAOS = [
    "KORD",  # Chicago O'Hare
    "KDFW",  # Dallas/Fort Worth
    "EGLL",  # London Heathrow
    "RJTT",  # Tokyo Haneda
    "KLAX",  # Los Angeles
    "LFPG",  # Paris Charles de Gaulle
    "KDEN",  # Denver
    "WSSS",  # Singapore Changi
    "VOBL",  # Bengaluru
    "VIDP",  # Delhi
]


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

API_MARKET_BASE_URL = (
    "https://prod.api.market/api/v1/aedbx/aerodatabox"
)

RAW_DATA_DIR = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "aerodatabox"
    / "discovery"
)

SUMMARY_DIR = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "aerodatabox"
)

WAIT_BETWEEN_SNAPSHOTS_SECONDS = 10 * 60


# ---------------------------------------------------------
# API
# ---------------------------------------------------------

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

    # HTTP 204 means the API has no content for this airport.
    if response.status_code == 204:
        print("  ⚠ HTTP 204 — no data returned")
        return None

    response.raise_for_status()

    try:
        return response.json()

    except ValueError:
        print(f"    HTTP status: {response.status_code}")
        print(
            f"    Content-Type: "
            f"{response.headers.get('Content-Type')}"
        )
        print(
            f"    Response body: "
            f"{response.text[:500]!r}"
        )
        raise


# ---------------------------------------------------------
# Data extraction
# ---------------------------------------------------------

FLIGHT_GROUPS = (
    "arrivals",
    "departures",
    "scheduledArrivals",
    "scheduledDepartures",
)


def get_flights(payload: dict | list | None) -> list[dict]:

    if not isinstance(payload, dict):
        return []

    flights = []

    for group in FLIGHT_GROUPS:
        records = payload.get(group, [])

        if isinstance(records, list):
            flights.extend(
                record
                for record in records
                if isinstance(record, dict)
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


def analyse_payload(
    airport_icao: str,
    snapshot: int,
    timestamp: str,
    payload: dict | list | None,
) -> dict:

    flights = get_flights(payload)

    total_flights = len(flights)

    position_records = 0

    aircraft_registrations = set()
    aircraft_modes = set()

    flight_numbers = set()

    for flight in flights:

        # Flight number
        number = flight.get("number")

        if number:
            flight_numbers.add(str(number))

        # Aircraft information
        registration = get_nested(
            flight,
            "aircraft",
            "reg",
        )

        mode_s = get_nested(
            flight,
            "aircraft",
            "modeS",
        )

        if registration:
            aircraft_registrations.add(
                str(registration)
            )

        if mode_s:
            aircraft_modes.add(
                str(mode_s)
            )

        # Live position
        lat = get_nested(
            flight,
            "location",
            "lat",
        )

        lon = get_nested(
            flight,
            "location",
            "lon",
        )

        reported_at = get_nested(
            flight,
            "location",
            "reportedAtUtc",
        )

        if (
            lat is not None
            and lon is not None
            and reported_at
        ):
            position_records += 1

    return {
        "snapshot": snapshot,
        "collection_timestamp_utc": timestamp,
        "airport_icao": airport_icao,
        "total_flight_records": total_flights,
        "position_records": position_records,
        "unique_flight_numbers": len(flight_numbers),
        "unique_registrations": len(
            aircraft_registrations
        ),
        "unique_mode_s": len(
            aircraft_modes
        ),
        "status": (
            "no_data"
            if payload is None
            else "success"
        ),
    }


# ---------------------------------------------------------
# Save JSON
# ---------------------------------------------------------

def save_raw_payload(
    snapshot_directory: Path,
    airport_icao: str,
    payload: dict | list,
) -> Path:

    output_path = (
        snapshot_directory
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


# ---------------------------------------------------------
# Main
# ---------------------------------------------------------

def main() -> int:

    api_key = get_aerodatabox_api_key()

    if not api_key:
        print(
            "Missing AeroDataBox key. Add "
            "AERODATABOX_API_KEY to .env.",
            file=sys.stderr,
        )
        return 1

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

    print("=" * 65)
    print("AeroDataBox airport discovery experiment")
    print("=" * 65)
    print(f"Airports:       {len(AIRPORT_ICAOS)}")
    print("Snapshots:      2")
    print("Total API calls: 20")
    print("Interval:       10 minutes")
    print(f"Experiment:     {experiment_timestamp}")
    print("=" * 65)

    results = []

    for snapshot in range(1, 3):

        snapshot_timestamp = (
            datetime.now(UTC)
            .strftime("%Y%m%dT%H%M%SZ")
        )

        snapshot_directory = (
            experiment_directory
            / f"snapshot_{snapshot}_{snapshot_timestamp}"
        )

        snapshot_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        print()
        print("=" * 65)
        print(
            f"SNAPSHOT {snapshot}/2"
        )
        print(
            f"Time: {snapshot_timestamp}"
        )
        print("=" * 65)

        for index, airport_icao in enumerate(
            AIRPORT_ICAOS,
            start=1,
        ):

            print(
                f"\n[{index}/{len(AIRPORT_ICAOS)}] "
                f"Fetching {airport_icao}..."
            )

            try:

                payload = fetch_airport_data(
                    api_key,
                    airport_icao,
                )

                if payload is None:

                    results.append(
                        analyse_payload(
                            airport_icao,
                            snapshot,
                            snapshot_timestamp,
                            None,
                        )
                    )

                    continue

                output_path = save_raw_payload(
                    snapshot_directory,
                    airport_icao,
                    payload,
                )

                result = analyse_payload(
                    airport_icao,
                    snapshot,
                    snapshot_timestamp,
                    payload,
                )

                results.append(result)

                print(
                    f"  ✓ Saved {output_path.name}"
                )

                print(
                    f"    Flights: "
                    f"{result['total_flight_records']}"
                )

                print(
                    f"    Positions: "
                    f"{result['position_records']}"
                )

                print(
                    f"    Registrations: "
                    f"{result['unique_registrations']}"
                )

                print(
                    f"    Mode-S: "
                    f"{result['unique_mode_s']}"
                )

            except requests.RequestException as error:

                print(
                    f"  ✗ Request failed: {error}"
                )

                results.append(
                    {
                        "snapshot": snapshot,
                        "collection_timestamp_utc":
                            snapshot_timestamp,
                        "airport_icao":
                            airport_icao,
                        "total_flight_records": 0,
                        "position_records": 0,
                        "unique_flight_numbers": 0,
                        "unique_registrations": 0,
                        "unique_mode_s": 0,
                        "status": "request_failed",
                    }
                )

            except ValueError as error:

                print(
                    f"  ✗ Invalid JSON: {error}"
                )

                results.append(
                    {
                        "snapshot": snapshot,
                        "collection_timestamp_utc":
                            snapshot_timestamp,
                        "airport_icao":
                            airport_icao,
                        "total_flight_records": 0,
                        "position_records": 0,
                        "unique_flight_numbers": 0,
                        "unique_registrations": 0,
                        "unique_mode_s": 0,
                        "status": "invalid_json",
                    }
                )

        # Wait before second snapshot.
        if snapshot == 1:

            print()
            print("=" * 65)
            print(
                "Snapshot 1 complete."
            )
            print(
                "Waiting 10 minutes before "
                "snapshot 2..."
            )
            print("=" * 65)

            time.sleep(
                WAIT_BETWEEN_SNAPSHOTS_SECONDS
            )

    # -----------------------------------------------------
    # Save summary
    # -----------------------------------------------------

    SUMMARY_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    summary_path = (
        SUMMARY_DIR
        / f"airport_discovery_"
        f"{experiment_timestamp}.csv"
    )

    fieldnames = [
        "snapshot",
        "collection_timestamp_utc",
        "airport_icao",
        "total_flight_records",
        "position_records",
        "unique_flight_numbers",
        "unique_registrations",
        "unique_mode_s",
        "status",
    ]

    with summary_path.open(
        "w",
        newline="",
        encoding="utf-8",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
        )

        writer.writeheader()
        writer.writerows(results)

    # -----------------------------------------------------
    # Final display
    # -----------------------------------------------------

    print()
    print("=" * 65)
    print("DISCOVERY COMPLETE")
    print("=" * 65)

    successful = sum(
        result["status"] == "success"
        for result in results
    )

    no_data = sum(
        result["status"] == "no_data"
        for result in results
    )

    failed = len(results) - successful - no_data

    total_positions = sum(
        result["position_records"]
        for result in results
    )

    print(
        f"Successful calls: {successful}"
    )

    print(
        f"No-data calls:    {no_data}"
    )

    print(
        f"Failed calls:     {failed}"
    )

    print(
        f"Position records: {total_positions}"
    )

    print(
        f"Summary:          {summary_path}"
    )

    print(
        f"Raw data:         {experiment_directory}"
    )

    print("=" * 65)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())