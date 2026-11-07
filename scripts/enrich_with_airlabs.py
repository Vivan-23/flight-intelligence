"""
Enrich the merged AeroDataBox trajectory dataset with AirLabs.

IMPORTANT:
- This script makes AirLabs API calls.
- It NEVER overwrites AeroDataBox values.
- AirLabs values are stored in `airlabs_*` columns.
- The Flight Info endpoint returns the closest live/scheduled/landed
  flight for a flight number, so this script treats AirLabs primarily as
  enrichment/validation rather than blindly replacing historical telemetry.
- Unique flight lookups are cached to avoid repeated API calls.

Default:
    input  = data/processed/aerodatabox_trajectories_merged.csv
    output = data/processed/aerodatabox_airlabs_enriched.csv
    cache  = data/raw/airlabs/flight_cache.json
    max API calls = 120

Run:
    python scripts/enrich_with_airlabs.py

Or:
    python scripts/enrich_with_airlabs.py ^
        --input data/processed/aerodatabox_trajectories_merged.csv ^
        --output data/processed/aerodatabox_airlabs_enriched.csv ^
        --max-calls 120
"""

from __future__ import annotations
import argparse
import json
import os
import time
from pathlib import Path

import pandas as pd
import requests


BASE_URL = "https://airlabs.co/api/v9/flight"

# Fields useful for this project. `_fields` keeps responses small.
AIRLABS_FIELDS = ",".join([
    "hex",
    "reg_number",
    "aircraft_icao",
    "flag",
    "lat",
    "lng",
    "alt",
    "dir",
    "speed",
    "v_speed",
    "squawk",
    "airline_iata",
    "airline_icao",
    "flight_number",
    "flight_icao",
    "flight_iata",
    "cs_airline_iata",
    "cs_flight_number",
    "cs_flight_iata",
    "dep_icao",
    "dep_iata",
    "dep_terminal",
    "dep_gate",
    "dep_time",
    "dep_time_utc",
    "dep_estimated",
    "dep_estimated_utc",
    "arr_icao",
    "arr_iata",
    "arr_terminal",
    "arr_gate",
    "arr_baggage",
    "arr_time",
    "arr_time_utc",
    "arr_estimated",
    "arr_estimated_utc",
    "duration",
    "delayed",
    "dep_delayed",
    "arr_delayed",
    "updated",
    "status",
    "model",
    "manufacturer",
    "msn",
    "type",
    "engine",
    "engine_count",
    "built",
    "age",
])
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from config import get_airlabs_api_key
def get_api_key() -> str:
    api_key = get_airlabs_api_key()

    if not api_key:
        raise RuntimeError(
            "Missing AirLabs API key. "
            "Add AIRLABS_API_KEY to .env."
        )

    return api_key


def clean(value):
    if value is None:
        return ""
    return str(value).strip()


def normalize_flight_number(
    flight_number: str,
    airline_code: str = "",
) -> str:
    """
    Normalize AeroDataBox flight numbers for AirLabs.

    Examples:
        6E 1037  -> 1037
        6E1037   -> 1037
        AI 202   -> 202
        1037     -> 1037

    AirLabs flight_iata should then be:
        airline IATA + numeric flight number
    """

    flight_number = clean(flight_number).upper()
    airline_code = clean(airline_code).upper()

    if not flight_number:
        return ""

    # Remove spaces, hyphens and other separators.
    compact = "".join(
        character
        for character in flight_number
        if character.isalnum()
    )

    # If the flight number already begins with the airline code,
    # remove that prefix.
    if airline_code and compact.startswith(airline_code):
        compact = compact[len(airline_code):]

    return compact


def cache_key(row: pd.Series) -> tuple[str, str]:
    """
    Build a correct AirLabs lookup key from the AeroDataBox row.
    """

    # -----------------------------------------------------
    # 1. Existing proper IATA/ICAO flight identifiers
    # -----------------------------------------------------

    flight_iata = clean(
        row.get("flight_iata")
    ).upper()

    flight_icao = clean(
        row.get("flight_icao")
    ).upper()

    # Only use an existing identifier if it isn't malformed.
    if flight_iata:
        flight_iata = flight_iata.replace(" ", "")

        airline_iata = clean(
            row.get("airline_iata")
        ).upper()

        if (
            airline_iata
            and flight_iata.startswith(
                airline_iata + airline_iata
            )
        ):
            flight_iata = flight_iata[
                len(airline_iata):
            ]

        return (
            "flight_iata",
            flight_iata,
        )

    if flight_icao:
        flight_icao = flight_icao.replace(" ", "")

        airline_icao = clean(
            row.get("airline_icao")
        ).upper()

        if (
            airline_icao
            and flight_icao.startswith(
                airline_icao + airline_icao
            )
        ):
            flight_icao = flight_icao[
                len(airline_icao):
            ]

        return (
            "flight_icao",
            flight_icao,
        )

    # -----------------------------------------------------
    # 2. Construct IATA identifier from AeroDataBox fields
    # -----------------------------------------------------

    airline_iata = clean(
        row.get("airline_iata")
    ).upper()

    flight_number = normalize_flight_number(
        row.get("flight_number", ""),
        airline_iata,
    )

    if airline_iata and flight_number:
        return (
            "flight_iata",
            f"{airline_iata}{flight_number}",
        )

    # -----------------------------------------------------
    # 3. Construct ICAO identifier as fallback
    # -----------------------------------------------------

    airline_icao = clean(
        row.get("airline_icao")
    ).upper()

    flight_number = normalize_flight_number(
        row.get("flight_number", ""),
        airline_icao,
    )

    if airline_icao and flight_number:
        return (
            "flight_icao",
            f"{airline_icao}{flight_number}",
        )

    return ("", "")


def load_cache(path: Path) -> dict:
    if not path.exists():
        return {}

    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)

        return data if isinstance(data, dict) else {}

    except (OSError, json.JSONDecodeError):
        print(f"[WARN] Could not read cache: {path}")
        return {}


def save_cache(path: Path, cache: dict) -> None:
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    tmp = path.with_suffix(".tmp")

    with tmp.open("w", encoding="utf-8") as f:
        json.dump(
            cache,
            f,
            indent=2,
            ensure_ascii=False,
        )

    tmp.replace(path)


def fetch_flight(
    api_key: str,
    key_type: str,
    key_value: str,
) -> dict | None:

    params = {
        "api_key": api_key,
        "_fields": AIRLABS_FIELDS,
        key_type: key_value,
    }

    response = requests.get(
        BASE_URL,
        params=params,
        timeout=30,
    )

    if response.status_code == 429:
        print("[WARN] AirLabs rate limit reached.")
        return None

    if response.status_code >= 400:
        print(
            f"[WARN] AirLabs HTTP {response.status_code}: "
            f"{response.text[:300]}"
        )
        return None

    try:
        payload = response.json()
    except ValueError:
        print("[WARN] AirLabs returned invalid JSON.")
        return None

    if not isinstance(payload, dict):
        return None

    # AirLabs normally returns {"response": {...}}.
    result = payload.get("response")

    if not isinstance(result, dict):
        return None

    return result


def make_airlabs_columns(result: dict) -> dict:
    """
    Store AirLabs data with an explicit prefix so provenance is never lost.
    """
    return {
        f"airlabs_{key}": value
        for key, value in result.items()
    }


def route_match(row: pd.Series, result: dict) -> bool:
    """
    Conservative validation:
    If both sides are available from both sources, require them to agree.

    If route information is absent from either source, do not reject the
    result solely because of that.
    """
    checks = []

    adb_dep = clean(row.get("departure_icao")).upper()
    adb_arr = clean(row.get("arrival_icao")).upper()

    al_dep = clean(result.get("dep_icao")).upper()
    al_arr = clean(result.get("arr_icao")).upper()

    if adb_dep and al_dep:
        checks.append(adb_dep == al_dep)

    if adb_arr and al_arr:
        checks.append(adb_arr == al_arr)

    if not checks:
        return True

    return all(checks)


def identity_match(row: pd.Series, result: dict) -> bool:
    """
    Check aircraft identity when both sources provide it.
    """
    adb_mode_s = clean(row.get("mode_s")).upper()
    adb_reg = clean(row.get("registration")).upper()

    al_hex = clean(result.get("hex")).upper()
    al_reg = clean(result.get("reg_number")).upper()

    if adb_mode_s and al_hex:
        return adb_mode_s == al_hex

    if adb_reg and al_reg:
        return adb_reg == al_reg

    # No comparable identity available.
    return True


def calculate_completeness(df: pd.DataFrame) -> pd.Series:
    fields = [
        "latitude",
        "longitude",
        "altitude_ft",
        "ground_speed_kt",
        "heading_deg",
        "aircraft_model",
        "departure_icao",
        "arrival_icao",
        "observation_time",
    ]

    available = [
        field
        for field in fields
        if field in df.columns
    ]

    if not available:
        return pd.Series(
            0.0,
            index=df.index,
        )

    return (
        df[available]
        .replace("", pd.NA)
        .notna()
        .mean(axis=1)
        .round(3)
    )


def main() -> int:

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        default=Path(
            "data/processed/aerodatabox_trajectories_merged.csv"
        ),
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "data/processed/aerodatabox_airlabs_enriched.csv"
        ),
    )

    parser.add_argument(
        "--cache",
        type=Path,
        default=Path(
            "data/raw/airlabs/flight_cache.json"
        ),
    )

    parser.add_argument(
        "--max-calls",
        type=int,
        default=120,
    )

    args = parser.parse_args()

    if not args.input.exists():
        raise FileNotFoundError(
            f"Input CSV not found: {args.input}"
        )

    if args.max_calls <= 0:
        raise ValueError("--max-calls must be > 0")

    api_key = get_api_key()

    print("=" * 72)
    print("AIRLABS FLIGHT ENRICHMENT")
    print("=" * 72)
    print(f"Input     : {args.input}")
    print(f"Output    : {args.output}")
    print(f"Cache     : {args.cache}")
    print(f"Max calls : {args.max_calls}")
    print()

    df = pd.read_csv(
        args.input,
        dtype="string",
        keep_default_na=False,
    )

    print(f"Rows loaded: {len(df):,}")

    # --------------------------------------------------------
    # Build unique lookup keys.
    # --------------------------------------------------------
    lookup_rows = {}

    for index, row in df.iterrows():

        key_type, key_value = cache_key(row)

        if key_type and key_value:
            lookup_rows.setdefault(
                (key_type, key_value),
                index,
            )

    print(
        f"Unique flight lookup keys: "
        f"{len(lookup_rows):,}"
    )

    cache = load_cache(args.cache)

    results_by_key = {}

    calls_used = 0
    cache_hits = 0
    successful = 0
    no_result = 0
    errors = 0

    # --------------------------------------------------------
    # Prioritize flights whose trajectory data has gaps.
    #
    # We still cache by flight key, so only one request is made
    # per unique flight.
    # --------------------------------------------------------
    candidates = []

    for key, representative_index in lookup_rows.items():

        row = df.loc[representative_index]

        missing_score = 0

        for field in [
            "latitude",
            "longitude",
            "altitude_ft",
            "ground_speed_kt",
            "heading_deg",
            "aircraft_model",
        ]:
            if clean(row.get(field)) == "":
                missing_score += 1

        candidates.append(
            (
                -missing_score,
                key,
                representative_index,
            )
        )

    candidates.sort()

    for _, key, representative_index in candidates:

        key_type, key_value = key
        cache_id = f"{key_type}:{key_value}"
        if cache_id in cache:

            result = cache[cache_id]

            # Ignore old failed lookups from the previous malformed
            # flight identifier construction.
            if (
                isinstance(result, dict)
                and result.get("_no_result") is True
            ):
                del cache[cache_id]
                save_cache(args.cache, cache)
            else:
                cache_hits += 1

                if isinstance(result, dict):
                    results_by_key[key] = result

                continue
        

        if calls_used >= args.max_calls:
            break

        row = df.loc[representative_index]

        print(
            f"[{calls_used + 1}/{args.max_calls}] "
            f"{key_type}={key_value}"
        )

        print(
            f"    AeroDataBox: "
            f"{clean(row.get('airline_iata'))} "
            f"{clean(row.get('flight_number'))}"
        )

        print(
            f"    AirLabs:     "
            f"{key_value}"
        )

        result = fetch_flight(
            api_key,
            key_type,
            key_value,
        )

        calls_used += 1

        if result is None:
            cache[cache_id] = {
                "_no_result": True,
            }
            no_result += 1
            save_cache(args.cache, cache)
            continue

        cache[cache_id] = result
        results_by_key[key] = result

        successful += 1

        save_cache(
            args.cache,
            cache,
        )

        # Be polite to the provider.
        time.sleep(0.15)

    # --------------------------------------------------------
    # Add prefixed AirLabs columns.
    # --------------------------------------------------------
    all_airlabs_keys = set()

    for result in results_by_key.values():
        all_airlabs_keys.update(result.keys())

    for key in sorted(all_airlabs_keys):
        column = f"airlabs_{key}"

        if column not in df.columns:
            df[column] = ""

    # Validation flags.
    for column in [
        "airlabs_lookup_key",
        "airlabs_result_found",
        "airlabs_route_match",
        "airlabs_identity_match",
        "airlabs_validation_status",
    ]:
        df[column] = ""

    # --------------------------------------------------------
    # Apply results to all rows belonging to each flight.
    # --------------------------------------------------------
    enriched_rows = 0
    route_matches = 0
    identity_matches = 0

    for index, row in df.iterrows():

        key_type, key_value = cache_key(row)

        if not key_type:
            continue

        key = (key_type, key_value)

        result = results_by_key.get(key)

        if not result:
            continue

        enriched_rows += 1

        for field, value in make_airlabs_columns(
            result
        ).items():

            df.at[index, field] = value

        route_ok = route_match(
            row,
            result,
        )

        identity_ok = identity_match(
            row,
            result,
        )

        df.at[
            index,
            "airlabs_lookup_key",
        ] = f"{key_type}:{key_value}"

        df.at[
            index,
            "airlabs_result_found",
        ] = "true"

        df.at[
            index,
            "airlabs_route_match",
        ] = str(route_ok).lower()

        df.at[
            index,
            "airlabs_identity_match",
        ] = str(identity_ok).lower()

        if route_ok and identity_ok:
            df.at[
                index,
                "airlabs_validation_status",
            ] = "match"

            route_matches += int(route_ok)
            identity_matches += int(identity_ok)

        elif route_ok:
            df.at[
                index,
                "airlabs_validation_status",
            ] = "route_match_identity_conflict"

        elif identity_ok:
            df.at[
                index,
                "airlabs_validation_status",
            ] = "identity_match_route_conflict"

        else:
            df.at[
                index,
                "airlabs_validation_status",
            ] = "conflict"

    # --------------------------------------------------------
    # Never use AirLabs to overwrite AeroDataBox.
    #
    # Instead create explicit candidate values for future
    # gold-dataset resolution.
    # --------------------------------------------------------
    candidate_pairs = [
        (
            "latitude",
            "airlabs_lat",
            "airlabs_lat_candidate",
        ),
        (
            "longitude",
            "airlabs_lng",
            "airlabs_lng_candidate",
        ),
        (
            "altitude_ft",
            "airlabs_alt",
            "airlabs_alt_candidate",
        ),
        (
            "heading_deg",
            "airlabs_dir",
            "airlabs_heading_candidate",
        ),
        (
            "aircraft_model",
            "airlabs_model",
            "airlabs_aircraft_model_candidate",
        ),
        (
            "registration",
            "airlabs_reg_number",
            "airlabs_registration_candidate",
        ),
        (
            "mode_s",
            "airlabs_hex",
            "airlabs_mode_s_candidate",
        ),
        (
            "departure_icao",
            "airlabs_dep_icao",
            "airlabs_departure_candidate",
        ),
        (
            "arrival_icao",
            "airlabs_arr_icao",
            "airlabs_arrival_candidate",
        ),
    ]

    for adb_column, airlabs_column, candidate_column in candidate_pairs:

        if airlabs_column not in df.columns:
            df[candidate_column] = ""
            continue

        df[candidate_column] = ""

        missing_adb = (
            df[adb_column]
            .astype("string")
            .fillna("")
            .str.strip()
            .eq("")
        )

        df.loc[
            missing_adb,
            candidate_column,
        ] = (
            df.loc[
                missing_adb,
                airlabs_column,
            ]
            .astype("string")
        )

    # --------------------------------------------------------
    # Completeness score for later ranking.
    # --------------------------------------------------------
    df["aerodatabox_completeness_score"] = (
        calculate_completeness(df)
    )

    # --------------------------------------------------------
    # Save.
    # --------------------------------------------------------
    args.output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    df.to_csv(
        args.output,
        index=False,
        encoding="utf-8",
        lineterminator="\n",
    )

    # ========================================================
    # SUMMARY
    # ========================================================
    print()
    print("=" * 72)
    print("AIRLABS ENRICHMENT COMPLETE")
    print("=" * 72)

    print(
        f"Rows                       : "
        f"{len(df):,}"
    )

    print(
        f"Unique lookup keys         : "
        f"{len(lookup_rows):,}"
    )

    print(
        f"API calls used             : "
        f"{calls_used:,}"
    )

    print(
        f"Cache hits                 : "
        f"{cache_hits:,}"
    )

    print(
        f"Successful API results     : "
        f"{successful:,}"
    )

    print(
        f"No result                  : "
        f"{no_result:,}"
    )

    print(
        f"Rows receiving enrichment  : "
        f"{enriched_rows:,}"
    )

    print(
        f"Route matches              : "
        f"{route_matches:,}"
    )

    print(
        f"Identity matches           : "
        f"{identity_matches:,}"
    )

    print()
    print(
        "AeroDataBox fields were NOT overwritten."
    )

    print(
        "AirLabs values are stored as airlabs_* "
        "and *_candidate fields."
    )

    print()
    print(
        f"Output: {args.output}"
    )

    print(
        f"Cache : {args.cache}"
    )

    print("=" * 72)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
