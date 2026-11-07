"""Fetch the current flights around Mumbai (VABB) from AeroDataBox via API.market.

Run from the project root with:
    python scripts/test_aerodatabox.py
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


AIRPORT_ICAO = "VABB"
API_MARKET_URL = (
    "https://prod.api.market/api/v1/aedbx/aerodatabox"
    f"/flights/airports/icao/{AIRPORT_ICAO}"
)
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"


def main() -> int:
    api_key = get_aerodatabox_api_key()
    if not api_key:
        print(
            "Missing AeroDataBox key. Add AERODATABOX_API_KEY to .env "
            "(AERODATABASE_API_KEY is also supported).",
            file=sys.stderr,
        )
        return 1

    try:
        response = requests.get(
            API_MARKET_URL,
            headers={
                "accept": "application/json",
                "x-api-market-key": api_key,
            },
            # The FIDS endpoint defaults to offsetMinutes=-120,
            # durationMinutes=720, and direction=Both.
            params={"withLocation": "true"},
            timeout=30,
        )
        response.raise_for_status()
    except requests.RequestException as error:
        detail = ""
        if error.response is not None:
            detail = f" Response: {error.response.text[:500]}"
        print(f"AeroDataBox request failed: {error}.{detail}", file=sys.stderr)
        return 1

    try:
        payload = response.json()
    except requests.JSONDecodeError as error:
        print("AeroDataBox returned a non-JSON response.", file=sys.stderr)
        return 1

    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    output_path = RAW_DATA_DIR / f"aerodatabox_vabb_{timestamp}.json"
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(f"Saved AeroDataBox response to {output_path}")
    if isinstance(payload, dict):
        flight_groups = ("arrivals", "departures", "scheduledArrivals", "scheduledDepartures")
        count = sum(len(payload.get(group, [])) for group in flight_groups)
        print(f"Flight records found in common response groups: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
