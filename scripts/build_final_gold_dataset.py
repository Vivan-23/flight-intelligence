"""
Build the final Gold trajectory dataset using the existing Gold/AeroDataBox data,
AirLabs cache/API, and FlightAware AeroAPI.

IMPORTANT
---------
- Reads FLIGHTAWARE_API_KEY, AIRLABS_API_KEY from environment/.env/config.py.
- Does NOT require uploading .env.
- AirLabs calls default to 1000.
- FlightAware calls default to 1000.
- FlightAware historical track data is used as telemetry candidates.
- Existing AeroDataBox telemetry is NEVER blindly overwritten.
- API responses are cached locally so reruns do not repeat successful calls.
- The final training CSV contains only canonical model-ready columns.
- Raw/provider-specific data is kept in caches, not in the Gold training CSV.

Usage:
    python scripts/build_final_gold_dataset.py

Optional:
    python scripts/build_final_gold_dataset.py --max-airlabs-calls 1000 --max-flightaware-calls 1000

Expected input:
    data/processed/Gold/flight_trajectory_training.csv

Outputs:
    data/raw/airlabs/flight_cache.json
    data/raw/flightaware/flight_cache.json
    data/processed/Gold/flight_trajectory_final.csv
    data/processed/Gold/flight_trajectory_validation.csv
    data/processed/Gold/flight_trajectory_rejected.csv
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import pandas as pd
import requests


DEFAULT_INPUT = Path("data/processed/Gold/flight_trajectory_training.csv")
DEFAULT_GOLD = Path("data/processed/Gold/flight_trajectory_final.csv")
DEFAULT_VALIDATION = Path("data/processed/Gold/flight_trajectory_validation.csv")
DEFAULT_REJECTED = Path("data/processed/Gold/flight_trajectory_rejected.csv")

AIRLABS_CACHE = Path("data/raw/airlabs/flight_cache.json")
FLIGHTAWARE_CACHE = Path("data/raw/flightaware/flight_cache.json")

AIRLABS_URL = "https://airlabs.co/api/v9/flight"
FA_BASE = "https://aeroapi.flightaware.com/aeroapi"

# Keep the model-facing schema deliberately small.
MODEL_COLUMNS = [
    "aircraft_id",
    "flight_number",
    "call_sign",
    "airline_iata",
    "airline_icao",
    "aircraft_model",
    "registration",
    "departure_icao",
    "arrival_icao",
    "flight_direction",
    "flight_status",
    "latitude",
    "longitude",
    "altitude_ft",
    "pressure_altitude_ft",
    "ground_speed_kt",
    "heading_deg",
    "vertical_speed_fpm",
    "observation_time",
    "snapshot_timestamp_utc",
    "point_number",
    "time_gap_minutes",
    "elapsed_minutes",
    "hour_utc",
    "day_of_week",
    "minute_of_day",
]

TELEMETRY_FIELDS = [
    "latitude",
    "longitude",
    "altitude_ft",
    "ground_speed_kt",
    "heading_deg",
]

IDENTITY_FIELDS = [
    "aircraft_id",
    "registration",
    "call_sign",
    "flight_number",
]


def clean(x: Any) -> str:
    if x is None:
        return ""
    try:
        if pd.isna(x):
            return ""
    except Exception:
        pass
    return str(x).strip()


def load_env_file() -> None:
    """Load a local .env without requiring python-dotenv."""
    candidates = [
        Path(".env"),
        Path(__file__).resolve().parent.parent / ".env",
    ]

    for path in candidates:
        if not path.exists():
            continue

        try:
            for raw in path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue

                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")

                if key and key not in os.environ:
                    os.environ[key] = value
        except OSError:
            pass


def get_key(name: str) -> str:
    value = clean(os.getenv(name))
    if value:
        return value

    # Fall back to project config.py if available.
    try:
        import config  # type: ignore

        getter = getattr(config, f"get_{name.lower()}", None)
        if callable(getter):
            return clean(getter())
    except Exception:
        pass

    return ""


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}

    try:
        with path.open("r", encoding="utf-8") as f:
            value = json.load(f)
        return value if isinstance(value, dict) else {}
    except Exception as exc:
        print(f"[WARN] Could not read cache {path}: {exc}")
        return {}


def save_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")

    with tmp.open("w", encoding="utf-8") as f:
        json.dump(value, f, indent=2, ensure_ascii=False)

    tmp.replace(path)


def normalize_flight_number(value: Any, airline_iata: str = "") -> str:
    s = clean(value).upper()
    s = re.sub(r"\s+", "", s)

    code = clean(airline_iata).upper()

    if code and s.startswith(code + code):
        s = s[len(code):]

    if code and s.startswith(code) and len(s) > len(code):
        # Do not remove a legitimate airline code twice.
        suffix = s[len(code):]
        if suffix.isdigit():
            s = suffix

    return s


def make_iata(row: pd.Series) -> str:
    airline = clean(row.get("airline_iata")).upper()
    number = normalize_flight_number(row.get("flight_number"), airline)

    if airline and number:
        return airline + number

    return ""


def make_icao(row: pd.Series) -> str:
    airline = clean(row.get("airline_icao")).upper()
    number = normalize_flight_number(row.get("flight_number"), airline)

    if airline and number:
        return airline + number

    return ""


def flight_key(row: pd.Series) -> str:
    iata = make_iata(row)
    if iata:
        return "flight_iata:" + iata

    icao = make_icao(row)
    if icao:
        return "flight_icao:" + icao

    return ""


def load_airlabs_key() -> str:
    return get_key("AIRLABS_API_KEY")


def load_flightaware_key() -> str:
    return get_key("FLIGHTAWARE_API_KEY")


def airlabs_fetch(api_key: str, key: str) -> dict | None:
    key_type, key_value = key.split(":", 1)

    params = {
        "api_key": api_key,
        key_type: key_value,
    }

    try:
        r = requests.get(AIRLABS_URL, params=params, timeout=30)
    except requests.RequestException as exc:
        print(f"[WARN] AirLabs request failed: {exc}")
        return None

    if r.status_code == 429:
        print("[WARN] AirLabs rate limit reached.")
        return None

    if r.status_code >= 400:
        print(f"[WARN] AirLabs HTTP {r.status_code}: {r.text[:250]}")
        return None

    try:
        payload = r.json()
    except ValueError:
        return None

    result = payload.get("response") if isinstance(payload, dict) else None
    return result if isinstance(result, dict) else None


def flightaware_get(api_key: str, path: str, params: dict | None = None) -> dict | None:
    headers = {"x-apikey": api_key}

    try:
        r = requests.get(
            FA_BASE + path,
            headers=headers,
            params=params or {},
            timeout=45,
        )
    except requests.RequestException as exc:
        print(f"[WARN] FlightAware request failed: {exc}")
        return None

    if r.status_code == 429:
        print("[WARN] FlightAware rate limit reached.")
        return None

    if r.status_code >= 400:
        print(f"[WARN] FlightAware HTTP {r.status_code}: {r.text[:300]}")
        return None

    try:
        payload = r.json()
    except ValueError:
        return None

    return payload if isinstance(payload, dict) else None


def route_match(row: pd.Series, result: dict) -> bool:
    checks = []

    dep = clean(row.get("departure_icao")).upper()
    arr = clean(row.get("arrival_icao")).upper()

    al_dep = clean(result.get("dep_icao") or result.get("origin", {}).get("code_icao")).upper()
    al_arr = clean(result.get("arr_icao") or result.get("destination", {}).get("code_icao")).upper()

    if dep and al_dep:
        checks.append(dep == al_dep)

    if arr and al_arr:
        checks.append(arr == al_arr)

    return all(checks) if checks else True


def identity_match(row: pd.Series, result: dict) -> bool:
    adb_reg = clean(row.get("registration")).upper()
    adb_hex = clean(row.get("mode_s")).upper()

    al_reg = clean(
        result.get("reg_number")
        or result.get("registration")
        or result.get("tail")
    ).upper()

    al_hex = clean(
        result.get("hex")
        or result.get("mode_s")
    ).upper()

    if adb_reg and al_reg:
        return adb_reg == al_reg

    if adb_hex and al_hex:
        return adb_hex == al_hex

    return True


def airlabs_confidence(row: pd.Series, result: dict) -> float:
    score = 0.0

    if route_match(row, result):
        score += 0.5

    if identity_match(row, result):
        score += 0.3

    if result.get("status"):
        score += 0.1

    if any(result.get(k) is not None for k in ["lat", "lng", "alt", "dir"]):
        score += 0.1

    return min(score, 1.0)


def build_candidates(df: pd.DataFrame, cache: dict) -> list[tuple[float, str, int]]:
    """
    Rank flights for API enrichment.

    This is deliberately simple: missing telemetry and sparse trajectories
    get priority. Cached results cost no calls.
    """
    work = df.copy()

    if "trajectory_key" in work.columns:
        group_sizes = work.groupby("trajectory_key")["observation_time"].transform("count")
    else:
        group_sizes = work.groupby(
            ["flight_number", "departure_icao", "arrival_icao"],
            dropna=False
        )["observation_time"].transform("count")

    candidates = {}

    for idx, row in work.iterrows():
        key = flight_key(row)
        if not key:
            continue

        score = 0.0

        missing = sum(
            clean(row.get(field)) == ""
            for field in TELEMETRY_FIELDS
        )
        score += missing * 10

        count = int(group_sizes.loc[idx]) if idx in group_sizes.index else 1
        if count <= 1:
            score += 25
        elif count <= 2:
            score += 15
        elif count <= 4:
            score += 7

        if clean(row.get("flight_phase", "")).upper() in {"CLIMB", "DESCENT", "APPROACH", "TAKEOFF"}:
            score += 8

        if key in cache:
            # Cached results need no call; still retain for enrichment.
            score -= 1000

        if key not in candidates or score > candidates[key][0]:
            candidates[key] = (score, idx)

    return sorted(
        [(score, key, idx) for key, (score, idx) in candidates.items()],
        reverse=True,
    )


def get_flightaware_ident_candidates(row: pd.Series) -> list[str]:
    candidates = []

    for value in [
        row.get("call_sign"),
        row.get("flight_number"),
    ]:
        value = clean(value).upper().replace(" ", "")
        if value and value not in candidates:
            candidates.append(value)

    iata = make_iata(row)
    if iata and iata not in candidates:
        candidates.append(iata)

    icao = make_icao(row)
    if icao and icao not in candidates:
        candidates.append(icao)

    return candidates


def flightaware_history_lookup(
    api_key: str,
    row: pd.Series,
    cache: dict,
    calls_left: int,
) -> tuple[dict | None, int]:
    """
    Find the matching historical FlightAware flight, then retrieve its
    historical track.

    FlightAware's historical track endpoint is the valuable part here:
    it returns timestamp, latitude, longitude, groundspeed and altitude.
    """
    date = pd.to_datetime(
        row.get("observation_time"),
        utc=True,
        errors="coerce",
    )

    if pd.isna(date):
        return None, 0

    day_start = date.strftime("%Y-%m-%dT00:00:00Z")
    day_end = (date + pd.Timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")

    for ident in get_flightaware_ident_candidates(row):
        cache_id = f"history:{ident}:{date.strftime('%Y-%m-%d')}"

        if cache_id in cache:
            result = cache[cache_id]
            return result if isinstance(result, dict) else None, 0

        if calls_left <= 0:
            return None, 0

        payload = flightaware_get(
            api_key,
            f"/history/flights/{ident}",
            {
                "start": day_start,
                "end": day_end,
            },
        )

        calls_left -= 1

        if not payload:
            cache[cache_id] = {"_no_result": True}
            save_json(FLIGHTAWARE_CACHE, cache)
            continue

        flights = payload.get("flights", [])
        if not isinstance(flights, list):
            flights = []

        # Pick the flight whose origin/destination and scheduled/actual
        # operation time best agree with the training row.
        best = None
        best_score = -1e9

        target_dep = clean(row.get("departure_icao")).upper()
        target_arr = clean(row.get("arrival_icao")).upper()

        for flight in flights:
            if not isinstance(flight, dict):
                continue

            score = 0

            origin = flight.get("origin", {}) or {}
            destination = flight.get("destination", {}) or {}

            f_dep = clean(origin.get("code_icao")).upper()
            f_arr = clean(destination.get("code_icao")).upper()

            if target_dep and f_dep == target_dep:
                score += 50
            if target_arr and f_arr == target_arr:
                score += 50

            best_time = (
                flight.get("actual_out")
                or flight.get("scheduled_out")
                or flight.get("actual_off")
                or flight.get("scheduled_off")
            )

            t = pd.to_datetime(best_time, utc=True, errors="coerce")
            if not pd.isna(t):
                delta = abs((t - date).total_seconds()) / 3600
                score -= min(delta, 24)

            if score > best_score:
                best_score = score
                best = flight

        if best is None:
            cache[cache_id] = {"_no_result": True}
            save_json(FLIGHTAWARE_CACHE, cache)
            continue

        fa_id = clean(best.get("fa_flight_id") or best.get("id"))
        if not fa_id:
            cache[cache_id] = best
            save_json(FLIGHTAWARE_CACHE, cache)
            return best, 1

        track_cache_id = f"track:{fa_id}"

        if track_cache_id in cache:
            best["_track"] = cache[track_cache_id]
            cache[cache_id] = best
            return best, 1

        if calls_left <= 0:
            cache[cache_id] = best
            save_json(FLIGHTAWARE_CACHE, cache)
            return best, 1

        track = flightaware_get(
            api_key,
            f"/history/flights/{fa_id}/track",
        )
        calls_left -= 1

        if track:
            cache[track_cache_id] = track
            best["_track"] = track

        cache[cache_id] = best
        save_json(FLIGHTAWARE_CACHE, cache)

        return best, 2

    return None, 0


def extract_track_points(flight: dict) -> pd.DataFrame:
    track = flight.get("_track") if isinstance(flight, dict) else None

    if not isinstance(track, dict):
        return pd.DataFrame()

    points = track.get("positions") or track.get("data") or []

    if not isinstance(points, list):
        return pd.DataFrame()

    rows = []

    for p in points:
        if not isinstance(p, dict):
            continue

        timestamp = p.get("timestamp")
        if timestamp is None:
            continue

        ts = pd.to_datetime(timestamp, unit="s", utc=True, errors="coerce")
        if pd.isna(ts):
            continue

        lat = p.get("latitude")
        lon = p.get("longitude")

        if lat is None or lon is None:
            continue

        # FlightAware may expose altitude in hundreds of feet in older
        # structures and altitudeFeet in newer structures.
        altitude = p.get("altitudeFeet")

        if altitude is None and p.get("altitude") is not None:
            try:
                altitude = float(p["altitude"]) * 100.0
            except (TypeError, ValueError):
                altitude = None

        rows.append(
            {
                "time": ts,
                "latitude": float(lat),
                "longitude": float(lon),
                "altitude_ft": altitude,
                "ground_speed_kt": p.get("groundspeed"),
                "altitude_change": p.get("altitudeChange"),
                "update_type": p.get("updateType"),
            }
        )

    return pd.DataFrame(rows)


def nearest_track_point(
    observation_time: pd.Timestamp,
    track: pd.DataFrame,
    tolerance_minutes: float = 8.0,
) -> dict | None:
    if track.empty or pd.isna(observation_time):
        return None

    delta = (
        (track["time"] - observation_time)
        .abs()
        .dt.total_seconds()
        .abs()
    )

    idx = delta.idxmin()

    if delta.loc[idx] > tolerance_minutes * 60:
        return None

    return track.loc[idx].to_dict()


def apply_authoritative_candidates(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """
    Fill only missing canonical values from validated AirLabs/FlightAware
    candidates. Existing good telemetry remains authoritative.

    FlightAware track candidates are handled only when they match the same
    flight's route/identity and are temporally close.
    """
    rejected = []

    for col in MODEL_COLUMNS:
        if col not in df.columns:
            df[col] = pd.NA

    for idx, row in df.iterrows():
        # AirLabs candidates.
        al = row.get("_airlabs_result")
        if isinstance(al, dict):
            confidence = airlabs_confidence(row, al)

            if confidence >= 0.8:
                mappings = {
                    "latitude": al.get("lat"),
                    "longitude": al.get("lng"),
                    "altitude_ft": al.get("alt"),
                    "heading_deg": al.get("dir"),
                    "aircraft_model": al.get("model"),
                    "registration": al.get("reg_number"),
                    "departure_icao": al.get("dep_icao"),
                    "arrival_icao": al.get("arr_icao"),
                    "airline_iata": al.get("airline_iata"),
                    "airline_icao": al.get("airline_icao"),
                    "call_sign": al.get("flight_icao"),
                }

                for col, value in mappings.items():
                    if clean(df.at[idx, col]) == "" and value is not None:
                        df.at[idx, col] = value
            else:
                rejected.append(
                    {
                        "row_index": idx,
                        "provider": "airlabs",
                        "reason": "identity_or_route_conflict",
                        "confidence": confidence,
                    }
                )

        # FlightAware point candidate.
        fa_point = row.get("_flightaware_point")

        if isinstance(fa_point, dict):
            fa_mappings = {
                "latitude": fa_point.get("latitude"),
                "longitude": fa_point.get("longitude"),
                "altitude_ft": fa_point.get("altitude_ft"),
                "ground_speed_kt": fa_point.get("ground_speed_kt"),
            }

            for col, value in fa_mappings.items():
                if clean(df.at[idx, col]) == "" and value is not None:
                    df.at[idx, col] = value

            # Heading is deliberately not invented from a single point.

    return df, rejected


def fix_aircraft_ids(df: pd.DataFrame) -> pd.DataFrame:
    """
    Repair scientific-notation-looking aircraft IDs when registration/mode-S
    candidates are available. Never convert arbitrary identifiers to numbers.
    """
    bad_pattern = re.compile(r"^\d+(?:\.\d+)?E[+-]?\d+$", re.I)

    for idx, row in df.iterrows():
        current = clean(row.get("aircraft_id"))

        if not bad_pattern.match(current):
            continue

        candidates = [
            clean(row.get("registration")),
            clean(row.get("call_sign")),
        ]

        for candidate in candidates:
            if candidate and not bad_pattern.match(candidate):
                df.at[idx, "aircraft_id"] = candidate
                break

    return df


def deduplicate_final(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    df["observation_time"] = pd.to_datetime(
        df["observation_time"],
        utc=True,
        errors="coerce",
    )

    subset = [
        "aircraft_id",
        "flight_number",
        "departure_icao",
        "arrival_icao",
        "observation_time",
        "latitude",
        "longitude",
    ]

    subset = [c for c in subset if c in df.columns]

    before = len(df)
    df = df.drop_duplicates(subset=subset, keep="first")
    print(f"Duplicate telemetry rows removed: {before - len(df):,}")

    return df


def recalculate_time_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    df["observation_time"] = pd.to_datetime(
        df["observation_time"],
        utc=True,
        errors="coerce",
    )

    # Use trajectory key if present, otherwise reconstruct one.
    df["_trajectory_key"] = (
        df["aircraft_id"].astype("string").fillna("")
        + "|"
        + df["flight_number"].astype("string").fillna("")
        + "|"
        + df["departure_icao"].astype("string").fillna("")
        + "|"
        + df["arrival_icao"].astype("string").fillna("")
    )

    df = df.sort_values(
        ["_trajectory_key", "observation_time"],
        na_position="last",
    ).reset_index(drop=True)

    grouped = df.groupby("_trajectory_key", sort=False, dropna=False)

    df["point_number"] = grouped.cumcount() + 1

    previous = grouped["observation_time"].shift(1)

    df["time_gap_minutes"] = (
        (df["observation_time"] - previous)
        .dt.total_seconds()
        / 60
    )

    first = grouped["observation_time"].transform("min")

    df["elapsed_minutes"] = (
        (df["observation_time"] - first)
        .dt.total_seconds()
        / 60
    )

    df["hour_utc"] = df["observation_time"].dt.hour
    df["day_of_week"] = df["observation_time"].dt.dayofweek
    df["minute_of_day"] = (
        df["observation_time"].dt.hour * 60
        + df["observation_time"].dt.minute
    )

    return df.drop(columns=["_trajectory_key"])


def validation_report(df: pd.DataFrame) -> pd.DataFrame:
    report = []

    def add(metric: str, value: Any):
        report.append({"metric": metric, "value": value})

    add("rows", len(df))
    add("unique_aircraft", df["aircraft_id"].nunique(dropna=True))
    add("unique_flights", df["flight_number"].nunique(dropna=True))

    for col in [
        "aircraft_id",
        "flight_number",
        "departure_icao",
        "arrival_icao",
        "observation_time",
        "latitude",
        "longitude",
        "altitude_ft",
        "ground_speed_kt",
        "heading_deg",
    ]:
        if col in df.columns:
            add(f"missing_{col}", int(df[col].isna().sum()))

    if "latitude" in df.columns:
        add("latitude_out_of_range", int(
            ((df["latitude"] < -90) | (df["latitude"] > 90)).sum()
        ))

    if "longitude" in df.columns:
        add("longitude_out_of_range", int(
            ((df["longitude"] < -180) | (df["longitude"] > 180)).sum()
        ))

    if "altitude_ft" in df.columns:
        add("negative_altitude", int((df["altitude_ft"] < -1500).sum()))

    if "ground_speed_kt" in df.columns:
        add("negative_ground_speed", int((df["ground_speed_kt"] < 0).sum()))

    return pd.DataFrame(report)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--validation-output", type=Path, default=DEFAULT_VALIDATION)
    parser.add_argument("--rejected-output", type=Path, default=DEFAULT_REJECTED)
    parser.add_argument("--max-airlabs-calls", type=int, default=1000)
    parser.add_argument("--max-flightaware-calls", type=int, default=1000)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    load_env_file()

    print("=" * 76)
    print("FINAL GOLD DATASET BUILDER")
    print("=" * 76)
    print(f"Input                  : {args.input}")
    print(f"AirLabs call budget    : {args.max_airlabs_calls}")
    print(f"FlightAware call budget: {args.max_flightaware_calls}")
    print()

    if not args.input.exists():
        raise FileNotFoundError(f"Input dataset not found: {args.input}")

    df = pd.read_csv(args.input, low_memory=False)

    for col in MODEL_COLUMNS:
        if col not in df.columns:
            df[col] = pd.NA

    print(f"Rows loaded: {len(df):,}")

    airlabs_key = load_airlabs_key()
    flightaware_key = load_flightaware_key()

    print(f"AirLabs key loaded      : {bool(airlabs_key)}")
    print(f"FlightAware key loaded  : {bool(flightaware_key)}")
    print()

    airlabs_cache = load_json(AIRLABS_CACHE)
    flightaware_cache = load_json(FLIGHTAWARE_CACHE)

    # ------------------------------------------------------------
    # AIRLABS
    # ------------------------------------------------------------
    candidates = build_candidates(df, airlabs_cache)

    airlabs_calls = 0
    airlabs_hits = 0
    airlabs_success = 0
    airlabs_results = {}

    print("=" * 76)
    print("AIRLABS")
    print("=" * 76)

    for score, key, representative_index in candidates:
        if key in airlabs_cache:
            result = airlabs_cache[key]

            if isinstance(result, dict) and not result.get("_no_result"):
                airlabs_results[key] = result
                airlabs_hits += 1

            continue

        if args.dry_run:
            continue

        if not airlabs_key:
            break

        if airlabs_calls >= args.max_airlabs_calls:
            break

        print(
            f"[AirLabs {airlabs_calls + 1}/{args.max_airlabs_calls}] "
            f"{key} score={score:.1f}"
        )

        result = airlabs_fetch(airlabs_key, key)

        airlabs_calls += 1

        if result:
            airlabs_cache[key] = result
            airlabs_results[key] = result
            airlabs_success += 1
        else:
            airlabs_cache[key] = {"_no_result": True}

        save_json(AIRLABS_CACHE, airlabs_cache)
        time.sleep(0.15)

    # Add cached results too.
    for key in candidates:
        if key in airlabs_cache:
            result = airlabs_cache[key]
            if isinstance(result, dict) and not result.get("_no_result"):
                airlabs_results[key] = result

    print(f"AirLabs calls used : {airlabs_calls}")
    print(f"AirLabs cache hits  : {airlabs_hits}")
    print(f"AirLabs successes   : {airlabs_success}")

    # ------------------------------------------------------------
    # FLIGHTAWARE
    # ------------------------------------------------------------
    print()
    print("=" * 76)
    print("FLIGHTAWARE")
    print("=" * 76)

    fa_calls = 0
    fa_success = 0

    # Work flight-by-flight, then attach nearest track point to every row.
    flight_groups = {}

    for idx, row in df.iterrows():
        key = flight_key(row)
        if key:
            flight_groups.setdefault(key, idx)

    fa_results = {}

    for key, representative_index in flight_groups.items():
        if fa_calls >= args.max_flightaware_calls:
            break

        if args.dry_run:
            continue

        if not flightaware_key:
            break

        row = df.loc[representative_index]

        result, used = flightaware_history_lookup(
            flightaware_key,
            row,
            flightaware_cache,
            args.max_flightaware_calls - fa_calls,
        )

        fa_calls += used

        if result:
            fa_results[key] = result
            fa_success += 1

        time.sleep(0.15)

    print(f"FlightAware calls used: {fa_calls}")
    print(f"FlightAware matches   : {fa_success}")

    # ------------------------------------------------------------
    # Attach provider candidates temporarily.
    # ------------------------------------------------------------
    df["_airlabs_result"] = [
        airlabs_results.get(flight_key(row))
        for _, row in df.iterrows()
    ]

    fa_points = []

    for _, row in df.iterrows():
        key = flight_key(row)
        result = fa_results.get(key)

        if not result:
            fa_points.append(None)
            continue

        track = extract_track_points(result)

        if track.empty:
            fa_points.append(None)
            continue

        obs = pd.to_datetime(
            row.get("observation_time"),
            utc=True,
            errors="coerce",
        )

        point = nearest_track_point(obs, track)

        # Require a fairly close temporal match before using the point.
        fa_points.append(point)

    df["_flightaware_point"] = fa_points

    # ------------------------------------------------------------
    # Reconcile
    # ------------------------------------------------------------
    df, rejected = apply_authoritative_candidates(df)

    df = fix_aircraft_ids(df)
    df = deduplicate_final(df)
    df = recalculate_time_features(df)

    # Remove temporary provider columns.
    temp_cols = [
        "_airlabs_result",
        "_flightaware_point",
    ]

    for col in temp_cols:
        if col in df.columns:
            df.drop(columns=[col], inplace=True)

    # Keep only model-facing columns.
    df = df[MODEL_COLUMNS].copy()

    # Normalize timestamp representation.
    df["observation_time"] = pd.to_datetime(
        df["observation_time"],
        utc=True,
        errors="coerce",
    )
    df["snapshot_timestamp_utc"] = pd.to_datetime(
        df["snapshot_timestamp_utc"],
        utc=True,
        errors="coerce",
    )

    # Hard physical validation.
    invalid = (
        df["latitude"].notna()
        & ((df["latitude"] < -90) | (df["latitude"] > 90))
    ) | (
        df["longitude"].notna()
        & ((df["longitude"] < -180) | (df["longitude"] > 180))
    )

    rejected_df = df.loc[invalid].copy()
    df = df.loc[~invalid].copy()

    # Write ISO timestamps.
    for col in ["observation_time", "snapshot_timestamp_utc"]:
        df[col] = df[col].apply(
            lambda x: x.isoformat().replace("+00:00", "Z")
            if pd.notna(x)
            else ""
        )

    # Keep identity as strings.
    for col in [
        "aircraft_id",
        "flight_number",
        "call_sign",
        "airline_iata",
        "airline_icao",
        "aircraft_model",
        "registration",
        "departure_icao",
        "arrival_icao",
        "flight_direction",
        "flight_status",
    ]:
        df[col] = df[col].astype("string")

    df = df.where(pd.notna(df), "")

    # ------------------------------------------------------------
    # Outputs
    # ------------------------------------------------------------
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.validation_output.parent.mkdir(parents=True, exist_ok=True)
    args.rejected_output.parent.mkdir(parents=True, exist_ok=True)

    df.to_csv(
        args.output,
        index=False,
        encoding="utf-8",
        lineterminator="\n",
    )

    report = validation_report(
        pd.read_csv(args.output, low_memory=False)
    )
    report.to_csv(
        args.validation_output,
        index=False,
        encoding="utf-8",
        lineterminator="\n",
    )

    if rejected_df.empty:
        rejected_df = pd.DataFrame(columns=MODEL_COLUMNS)

    rejected_df.to_csv(
        args.rejected_output,
        index=False,
        encoding="utf-8",
        lineterminator="\n",
    )

    print()
    print("=" * 76)
    print("FINAL GOLD DATASET COMPLETE")
    print("=" * 76)
    print(f"Final rows             : {len(df):,}")
    print(f"Rejected rows          : {len(rejected_df):,}")
    print(f"AirLabs calls          : {airlabs_calls}")
    print(f"AirLabs successes      : {airlabs_success}")
    print(f"FlightAware calls      : {fa_calls}")
    print(f"FlightAware matches    : {fa_success}")
    print()
    print(f"Gold CSV               : {args.output}")
    print(f"Validation report      : {args.validation_output}")
    print(f"Rejected rows          : {args.rejected_output}")
    print(f"AirLabs cache          : {AIRLABS_CACHE}")
    print(f"FlightAware cache      : {FLIGHTAWARE_CACHE}")
    print("=" * 76)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
