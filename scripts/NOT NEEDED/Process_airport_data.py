"""Process raw AeroDataBox FIDS JSON into a flat CSV.

Run from the project root with:

    python scripts/Process_airport_data.py

By default, the latest AeroDataBox collection is processed.

Output:
    data/processed/aerodatabox/<timestamp>_flights.csv
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any


# ---------------------------------------------------------
# Project paths
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

RAW_DATA_DIR = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "aerodatabox"
)

PROCESSED_DATA_DIR = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "aerodatabox"
)


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

# These are the FIDS groups returned by AeroDataBox.
FLIGHT_GROUPS = (
    "arrivals",
    "departures",
    "scheduledArrivals",
    "scheduledDepartures",
)


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

def find_latest_collection() -> Path:
    """Find the newest raw AeroDataBox collection directory."""

    if not RAW_DATA_DIR.exists():
        raise FileNotFoundError(
            f"Raw data directory does not exist:\n{RAW_DATA_DIR}"
        )

    collections = [
        path
        for path in RAW_DATA_DIR.iterdir()
        if path.is_dir()
    ]

    if not collections:
        raise FileNotFoundError(
            f"No AeroDataBox collections found in:\n{RAW_DATA_DIR}"
        )

    return max(collections, key=lambda path: path.name)


def flatten_dict(
    data: dict[str, Any],
    parent_key: str = "",
) -> dict[str, Any]:
    """
    Flatten nested dictionaries.

    Example:

        {
            "aircraft": {
                "reg": "G-XWBI",
                "model": "Airbus A350"
            }
        }

    becomes:

        {
            "aircraft_reg": "G-XWBI",
            "aircraft_model": "Airbus A350"
        }
    """

    flattened: dict[str, Any] = {}

    for key, value in data.items():

        new_key = (
            f"{parent_key}_{key}"
            if parent_key
            else key
        )

        if isinstance(value, dict):
            flattened.update(
                flatten_dict(
                    value,
                    new_key,
                )
            )

        elif isinstance(value, list):

            # Simple lists such as ["Basic", "Live"]
            # become "Basic | Live".
            if all(
                not isinstance(item, (dict, list))
                for item in value
            ):
                flattened[new_key] = " | ".join(
                    str(item)
                    for item in value
                )

            # Complex lists are preserved as JSON.
            else:
                flattened[new_key] = json.dumps(
                    value,
                    ensure_ascii=False,
                )

        else:
            flattened[new_key] = value

    return flattened


def load_json(file_path: Path) -> dict[str, Any]:
    """Load one AeroDataBox JSON file."""

    with file_path.open(
        "r",
        encoding="utf-8",
    ) as file:
        return json.load(file)


def extract_flights(
    payload: dict[str, Any],
    source_airport_icao: str,
    collection_timestamp: str,
) -> list[dict[str, Any]]:
    """Extract every flight record from an AeroDataBox response."""

    rows: list[dict[str, Any]] = []

    for group in FLIGHT_GROUPS:

        flights = payload.get(group, [])

        if not isinstance(flights, list):
            continue

        # Convert AeroDataBox group names into a simple direction.
        if group in (
            "arrivals",
            "scheduledArrivals",
        ):
            direction = "arrival"
        else:
            direction = "departure"

        for flight in flights:

            if not isinstance(flight, dict):
                continue

            # Flatten everything AeroDataBox gave us.
            row = flatten_dict(flight)

            # Add our own metadata.
            row["source_airport_icao"] = (
                source_airport_icao
            )

            row["direction"] = direction

            row["fids_group"] = group

            row["collection_timestamp"] = (
                collection_timestamp
            )

            rows.append(row)

    return rows


# ---------------------------------------------------------
# Main processing
# ---------------------------------------------------------

def main() -> int:

    try:
        collection_dir = find_latest_collection()

    except FileNotFoundError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    collection_timestamp = collection_dir.name

    json_files = sorted(
        collection_dir.glob("*.json")
    )

    if not json_files:
        print(
            f"No JSON files found in:\n{collection_dir}",
            file=sys.stderr,
        )
        return 1

    print("=" * 60)
    print("AeroDataBox raw data processing")
    print(f"Collection: {collection_timestamp}")
    print(f"JSON files: {len(json_files)}")
    print("=" * 60)

    all_rows: list[dict[str, Any]] = []

    successful_files = 0
    failed_files = 0

    # -----------------------------------------------------
    # Process every airport JSON
    # -----------------------------------------------------

    for json_file in json_files:

        airport_icao = json_file.stem.upper()

        print(
            f"\nProcessing {airport_icao}..."
        )

        try:

            payload = load_json(json_file)

            rows = extract_flights(
                payload=payload,
                source_airport_icao=airport_icao,
                collection_timestamp=collection_timestamp,
            )

            all_rows.extend(rows)

            print(
                f"  ✓ {len(rows)} flight records"
            )

            successful_files += 1

        except (
            json.JSONDecodeError,
            OSError,
            TypeError,
            ValueError,
        ) as error:

            print(
                f"  ✗ Failed: {error}"
            )

            failed_files += 1

    # -----------------------------------------------------
    # No data check
    # -----------------------------------------------------

    if not all_rows:

        print(
            "\nNo flight records were extracted.",
            file=sys.stderr,
        )

        return 1

    # -----------------------------------------------------
    # Build complete CSV column set
    # -----------------------------------------------------

    # Some flights contain fields that others don't.
    #
    # Example:
    #
    # Flight A has:
    #     aircraft_reg
    #
    # Flight B doesn't.
    #
    # We still want aircraft_reg as a column and
    # Flight B gets an empty cell.

    columns: list[str] = []

    seen_columns: set[str] = set()

    for row in all_rows:

        for column in row:

            if column not in seen_columns:
                seen_columns.add(column)
                columns.append(column)

    # Put important metadata first.
    priority_columns = [
        "collection_timestamp",
        "source_airport_icao",
        "direction",
        "fids_group",
        "number",
        "callSign",
        "status",
        "codeshareStatus",
        "isCargo",
    ]

    ordered_columns = [
        column
        for column in priority_columns
        if column in seen_columns
    ]

    ordered_columns.extend(
        column
        for column in columns
        if column not in ordered_columns
    )

    # -----------------------------------------------------
    # Output
    # -----------------------------------------------------

    PROCESSED_DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        PROCESSED_DATA_DIR
        / f"{collection_timestamp}_flights.csv"
    )

    with output_path.open(
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=ordered_columns,
            extrasaction="ignore",
        )

        writer.writeheader()

        for row in all_rows:
            writer.writerow(row)

    # -----------------------------------------------------
    # Summary
    # -----------------------------------------------------

    print("\n" + "=" * 60)
    print("Processing complete")
    print(f"Files processed: {successful_files}")
    print(f"Files failed:    {failed_files}")
    print(f"Flight records:  {len(all_rows)}")
    print(f"CSV columns:     {len(ordered_columns)}")
    print(f"Output:          {output_path}")
    print("=" * 60)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())