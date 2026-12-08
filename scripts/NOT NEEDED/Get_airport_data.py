"""Collect raw AeroDataBox FIDS data for the selected airports.

Run from the project root with:
    python scripts/Get_airport_data.py
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import requests

# Allow this script to be run directly while keeping credentials in the root config.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config import get_aerodatabox_api_key  # noqa: E402



import pandas as pd

AIRPORTS_CSV = PROJECT_ROOT.parent / "data" / "Airports.csv"


def get_airport_icaos() -> list[str]:
    df = pd.read_csv(AIRPORTS_CSV)

    if "icao_code" not in df.columns:
        raise ValueError(
            "Airports.csv must contain an 'icao_code' column."
        )

    return (
        df["icao_code"]
        .dropna()
        .astype(str)
        .str.strip()
        .str.upper()
        .tolist()
    )

AIRPORT_ICAOS = get_airport_icaos()
# ---------------------------------------------------------
# AeroDataBox
# ---------------------------------------------------------

API_MARKET_BASE_URL = (
    "https://prod.api.market/api/v1/aedbx/aerodatabox"
)

RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw" / "aerodatabox"


def fetch_airport_data(
    api_key: str,
    airport_icao: str,) -> dict | list:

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

    response.raise_for_status()

    try:
        return response.json()
    except ValueError:
        print(f"    HTTP status: {response.status_code}")
        print(f"    Content-Type: {response.headers.get('Content-Type')}")
        print(f"    Response body: {response.text[:500]!r}")
        raise


def count_flights(payload: dict | list) -> int:
    """Count flight records in the common AeroDataBox FIDS groups."""

    if not isinstance(payload, dict):
        return 0

    flight_groups = (
        "arrivals",
        "departures",
        "scheduledArrivals",
        "scheduledDepartures",
    )

    return sum(
        len(payload.get(group, []))
        for group in flight_groups
    )


def main() -> int:

    api_key = get_aerodatabox_api_key()

    if not api_key:
        print(
            "Missing AeroDataBox key. Add "
            "AERODATABOX_API_KEY to .env.",
            file=sys.stderr,
        )
        return 1

    # One timestamp identifies this entire collection run.
    run_timestamp = datetime.now(UTC).strftime(
        "%Y%m%dT%H%M%SZ"
    )

    run_directory = RAW_DATA_DIR / run_timestamp
    run_directory.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("AeroDataBox airport data collection")
    print(f"Collection: {run_timestamp}")
    print(f"Airports:   {len(AIRPORT_ICAOS)}")
    print("=" * 60)

    successful = 0
    failed = 0

    for airport_icao in ["VIGR","VISR"]:

        print(f"\nFetching {airport_icao}...")

        try:
            payload = fetch_airport_data(
                api_key,
                airport_icao,
            )

            output_path = (
                run_directory
                / f"{airport_icao}.json"
            )

            output_path.write_text(
                json.dumps(payload, indent=2),
                encoding="utf-8",
            )

            flight_count = count_flights(payload)

            print(
                f"  ✓ Saved {airport_icao}.json "
                f"({flight_count} flight records)"
            )

            successful += 1

        except requests.RequestException as error:

            print(
                f"  ✗ Request failed for {airport_icao}: "
                f"{error}"
            )

            if error.response is not None:
                print(
                    f"    Response: "
                    f"{error.response.text[:300]}"
                )

            failed += 1

        except ValueError as error:
            print(
                f"  ✗ Invalid JSON response for {airport_icao}: {error}"
            )
            failed += 1

    print("\n" + "=" * 60)
    print("Collection complete")
    print(f"Successful: {successful}")
    print(f"Failed:     {failed}")
    print(f"Raw data:   {run_directory}")
    print("=" * 60)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())