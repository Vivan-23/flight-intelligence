"""Analyze aircraft overlap between two AeroDataBox snapshots.

This uses existing raw JSON files only.
It makes ZERO API calls.

Run from the project root:
    python scripts/analyze_snapshot_overlap.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


# ---------------------------------------------------------
# Project setup
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DISCOVERY_ROOT = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "aerodatabox"
    / "discovery"
)


# ---------------------------------------------------------
# CHANGE THIS ONLY IF NEEDED
# ---------------------------------------------------------

# Put the timestamp of the discovery experiment here.
#
# Example:
# "20260817T172127Z"
#
EXPERIMENT_DIRECTORY = "20260817T172127Z"


AIRPORTS = [
    "KORD",
    "KDFW",
    "KDEN",
    "KLAX",
    "EGLL",
    "LFPG",
]


# ---------------------------------------------------------
# JSON helpers
# ---------------------------------------------------------

FLIGHT_GROUPS = (
    "arrivals",
    "departures",
    "scheduledArrivals",
    "scheduledDepartures",
)


def load_json(path: Path) -> dict | list:

    with path.open(
        "r",
        encoding="utf-8",
    ) as file:

        return json.load(file)


def get_flights(payload: dict | list) -> list[dict]:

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
    """Safely retrieve a nested value."""

    value = record

    for key in keys:

        if not isinstance(value, dict):
            return None

        value = value.get(key)

    return value


# ---------------------------------------------------------
# Aircraft identification
# ---------------------------------------------------------

def get_aircraft_identifier(
    flight: dict,
) -> tuple[str | None, str | None]:

    aircraft = flight.get("aircraft")

    if not isinstance(aircraft, dict):
        aircraft = {}

    mode_s = aircraft.get("modeS")
    registration = aircraft.get("reg")

    if mode_s:
        mode_s = str(mode_s).strip().upper()

    if registration:
        registration = str(
            registration
        ).strip().upper()

    return mode_s, registration


def build_aircraft_map(
    flights: list[dict],
) -> dict[str, dict]:

    aircraft_map = {}

    for flight in flights:

        mode_s, registration = (
            get_aircraft_identifier(flight)
        )

        # Mode-S is the preferred identifier because
        # registration can change while Mode-S identifies
        # the aircraft more reliably.
        identifier = mode_s or registration

        if not identifier:
            continue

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

        aircraft_map[identifier] = {
            "identifier": identifier,
            "mode_s": mode_s,
            "registration": registration,
            "flight_number": flight.get(
                "number"
            ),
            "latitude": lat,
            "longitude": lon,
            "reported_at_utc": reported_at,
            "has_position": (
                lat is not None
                and lon is not None
            ),
            "has_timestamp": bool(
                reported_at
            ),
            "has_complete_position": (
                lat is not None
                and lon is not None
                and reported_at
            ),
        }

    return aircraft_map


# ---------------------------------------------------------
# Snapshot location
# ---------------------------------------------------------

def find_snapshot_directories(
    experiment_directory: Path,
) -> tuple[Path, Path]:

    directories = sorted(
        path
        for path in experiment_directory.iterdir()
        if path.is_dir()
        and path.name.startswith("snapshot_")
    )

    if len(directories) < 2:

        raise RuntimeError(
            "Could not find two snapshot directories in:\n"
            f"{experiment_directory}"
        )

    return directories[0], directories[1]


# ---------------------------------------------------------
# Analyze one airport
# ---------------------------------------------------------

def analyze_airport(
    airport: str,
    snapshot_1: Path,
    snapshot_2: Path,
) -> dict | None:

    file_1 = snapshot_1 / f"{airport}.json"
    file_2 = snapshot_2 / f"{airport}.json"

    if not file_1.exists():

        print(
            f"  ⚠ Missing: {file_1.name}"
        )

        return None

    if not file_2.exists():

        print(
            f"  ⚠ Missing: {file_2.name}"
        )

        return None

    payload_1 = load_json(file_1)
    payload_2 = load_json(file_2)

    flights_1 = get_flights(payload_1)
    flights_2 = get_flights(payload_2)

    aircraft_1 = build_aircraft_map(
        flights_1
    )

    aircraft_2 = build_aircraft_map(
        flights_2
    )

    ids_1 = set(aircraft_1)
    ids_2 = set(aircraft_2)

    common_ids = ids_1 & ids_2

    position_ids_1 = {
        identifier
        for identifier, aircraft in aircraft_1.items()
        if aircraft["has_complete_position"]
    }

    position_ids_2 = {
        identifier
        for identifier, aircraft in aircraft_2.items()
        if aircraft["has_complete_position"]
    }

    common_position_ids = (
        position_ids_1 & position_ids_2
    )

    # These are aircraft that had a complete
    # position in BOTH snapshots.
    overlap_percentage = (
        len(common_position_ids)
        / min(
            len(position_ids_1),
            len(position_ids_2),
        )
        * 100
        if min(
            len(position_ids_1),
            len(position_ids_2),
        ) > 0
        else 0
    )

    return {
        "airport": airport,
        "flight_records_snapshot_1": len(
            flights_1
        ),
        "flight_records_snapshot_2": len(
            flights_2
        ),
        "unique_aircraft_snapshot_1": len(
            ids_1
        ),
        "unique_aircraft_snapshot_2": len(
            ids_2
        ),
        "position_aircraft_snapshot_1": len(
            position_ids_1
        ),
        "position_aircraft_snapshot_2": len(
            position_ids_2
        ),
        "aircraft_seen_in_both": len(
            common_ids
        ),
        "position_aircraft_seen_in_both": len(
            common_position_ids
        ),
        "position_overlap_percentage": round(
            overlap_percentage,
            2,
        ),
        "new_aircraft_snapshot_2": len(
            ids_2 - ids_1
        ),
        "aircraft_missing_snapshot_2": len(
            ids_1 - ids_2
        ),
        "common_aircraft": common_position_ids,
        "aircraft_snapshot_1": aircraft_1,
        "aircraft_snapshot_2": aircraft_2,
    }


# ---------------------------------------------------------
# Main
# ---------------------------------------------------------

def main() -> int:

    experiment_directory = (
        DISCOVERY_ROOT
        / EXPERIMENT_DIRECTORY
    )

    if not experiment_directory.exists():

        print(
            "ERROR: Discovery experiment directory "
            "does not exist:"
        )

        print(
            experiment_directory
        )

        print()
        print(
            "Change EXPERIMENT_DIRECTORY at the top "
            "of this script."
        )

        return 1

    try:

        snapshot_1, snapshot_2 = (
            find_snapshot_directories(
                experiment_directory
            )
        )

    except RuntimeError as error:

        print(f"ERROR: {error}")
        return 1

    print("=" * 75)
    print("AeroDataBox Snapshot Overlap Analysis")
    print("=" * 75)

    print(
        f"Experiment: {EXPERIMENT_DIRECTORY}"
    )

    print(
        f"Snapshot 1: {snapshot_1.name}"
    )

    print(
        f"Snapshot 2: {snapshot_2.name}"
    )

    print()
    print(
        "No API calls will be made."
    )

    print("=" * 75)

    results = []

    for airport in AIRPORTS:

        print()
        print(
            f"Analyzing {airport}..."
        )

        result = analyze_airport(
            airport,
            snapshot_1,
            snapshot_2,
        )

        if result is None:
            continue

        results.append(result)

        print(
            f"  Position aircraft S1: "
            f"{result['position_aircraft_snapshot_1']}"
        )

        print(
            f"  Position aircraft S2: "
            f"{result['position_aircraft_snapshot_2']}"
        )

        print(
            f"  Same aircraft with "
            f"positions in both: "
            f"{result['position_aircraft_seen_in_both']}"
        )

        print(
            f"  Position overlap: "
            f"{result['position_overlap_percentage']:.1f}%"
        )

        print(
            f"  New aircraft in S2: "
            f"{result['new_aircraft_snapshot_2']}"
        )

        print(
            f"  Missing from S2: "
            f"{result['aircraft_missing_snapshot_2']}"
        )

    # -----------------------------------------------------
    # Overall ranking
    # -----------------------------------------------------

    results.sort(
        key=lambda result: (
            result[
                "position_aircraft_seen_in_both"
            ],
            result[
                "position_overlap_percentage"
            ],
        ),
        reverse=True,
    )

    print()
    print("=" * 75)
    print("TRAJECTORY POTENTIAL RANKING")
    print("=" * 75)

    print(
        f"{'Airport':<10}"
        f"{'S1':>8}"
        f"{'S2':>8}"
        f"{'Repeated':>12}"
        f"{'Overlap':>12}"
    )

    print("-" * 75)

    for result in results:

        print(
            f"{result['airport']:<10}"
            f"{result['position_aircraft_snapshot_1']:>8}"
            f"{result['position_aircraft_snapshot_2']:>8}"
            f"{result['position_aircraft_seen_in_both']:>12}"
            f"{result['position_overlap_percentage']:>11.1f}%"
        )

    print("=" * 75)

    # -----------------------------------------------------
    # Detailed aircraft examples
    # -----------------------------------------------------

    print()
    print(
        "Example repeated aircraft:"
    )

    for result in results[:2]:

        print()
        print(
            f"{result['airport']}:"
        )

        common_ids = list(
            result["common_aircraft"]
        )[:10]

        for identifier in common_ids:

            aircraft_1 = (
                result[
                    "aircraft_snapshot_1"
                ][identifier]
            )

            aircraft_2 = (
                result[
                    "aircraft_snapshot_2"
                ][identifier]
            )

            print(
                f"  {identifier}"
                f" | {aircraft_1['registration']}"
                f" | "
                f"({aircraft_1['latitude']}, "
                f"{aircraft_1['longitude']})"
                f" → "
                f"({aircraft_2['latitude']}, "
                f"{aircraft_2['longitude']})"
            )

    print()
    print(
        "This analysis used existing JSON files only."
    )
    print(
        "API calls used: 0"
    )
    print("=" * 75)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())