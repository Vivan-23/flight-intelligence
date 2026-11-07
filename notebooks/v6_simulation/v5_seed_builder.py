
"""
V6 -> V5 seed builder.

Place this file at:
    flight-intelligence/notebooks/v6_simulation/v6_simulation/v5_seed_builder.py

Purpose:
    Convert a V6 flight instance into the exact 30-row physical seed
    DataFrame required by the existing V5 multimodel generator.

V5 generator expected by this adapter:
    generate_complete_flight_v5_multimodel(seed_df, destination_lat, destination_lon, ...)

The V5 model itself is NOT reimplemented or modified here.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Mapping

import numpy as np
import pandas as pd

WINDOW = 30
REALTIME_SAMPLE_SECONDS = 10

# V5 physical limits / defaults
MIN_SPEED_KT = 120.0
MAX_SPEED_KT = 520.0
MAX_ALTITUDE_FT = 43000.0


def _get(obj: Any, *names: str, default=None):
    """Read a field from either a dict-like object or an object attribute."""
    for name in names:
        if isinstance(obj, Mapping) and name in obj:
            return obj[name]
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


def _icao(value: Any) -> str:
    if value is None:
        raise ValueError("Airport ICAO is missing.")
    return str(value).strip().upper()


@lru_cache(maxsize=None)
def _airport_coordinates(icao: str) -> tuple[float, float]:
    normalized_icao = _icao(icao)
    from v6_simulation.config import AIRPORTS
    # Both domestic and explicitly configured long-distance routes use the
    # same coordinates as the scheduler and backend airport records.
    configured = AIRPORTS.get(normalized_icao)
    if configured is not None:
        return float(configured.lat), float(configured.lon)
    try:
        import airportsdata
    except ImportError as exc:
        raise ImportError(
            "Install airportsdata in the V6 .venv: "
            "python -m pip install airportsdata"
        ) from exc

    airports = airportsdata.load("ICAO")
    airport = airports.get(normalized_icao)
    if airport is None:
        # The V6 network deliberately includes a few regional airports that
        # are absent from some airportsdata snapshots.  Its own catalog is
        # authoritative for synthetic V6 flights, so use it as a fallback.
        try:
            from v6_simulation.config import AIRPORTS
            configured = AIRPORTS.get(normalized_icao)
        except ImportError:
            configured = None
        if configured is None:
            raise ValueError(f"No coordinates found for airport {icao}.")
        return float(configured.lat), float(configured.lon)
    return float(airport["lat"]), float(airport["lon"])


def _haversine_km(lat1, lon1, lat2, lon2) -> float:
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)

    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    )
    return 6371.0088 * 2 * math.asin(math.sqrt(max(0.0, min(1.0, a))))


def _bearing_deg(lat1, lon1, lat2, lon2) -> float:
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dl = math.radians(lon2 - lon1)

    y = math.sin(dl) * math.cos(p2)
    x = (
        math.cos(p1) * math.sin(p2)
        - math.sin(p1) * math.cos(p2) * math.cos(dl)
    )
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def _destination_point(lat, lon, bearing, distance_km) -> tuple[float, float]:
    radius = 6371.0088
    p1 = math.radians(lat)
    l1 = math.radians(lon)
    b = math.radians(bearing)
    angular = distance_km / radius

    p2 = math.asin(
        math.sin(p1) * math.cos(angular)
        + math.cos(p1) * math.sin(angular) * math.cos(b)
    )
    l2 = l1 + math.atan2(
        math.sin(b) * math.sin(angular) * math.cos(p1),
        math.cos(angular) - math.sin(p1) * math.sin(p2),
    )

    return (
        math.degrees(p2),
        ((math.degrees(l2) + 540.0) % 360.0) - 180.0,
    )


def _great_circle_point(
    origin_lat: float,
    origin_lon: float,
    destination_lat: float,
    destination_lon: float,
    fraction: float,
) -> tuple[float, float]:
    """
    Approximate a point along the great-circle route by moving from origin
    on the initial bearing. This is intentionally simple because V5 will
    take over the actual trajectory generation after the seed window.
    """
    fraction = float(np.clip(fraction, 0.0, 1.0))
    total = _haversine_km(
        origin_lat, origin_lon, destination_lat, destination_lon
    )
    bearing = _bearing_deg(
        origin_lat, origin_lon, destination_lat, destination_lon
    )
    return _destination_point(
        origin_lat, origin_lon, bearing, total * fraction
    )


def _parse_timestamp(value: Any) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)

    ts = pd.to_datetime(value, utc=True)
    return ts.to_pydatetime()


def _flight_id(flight: Any) -> str:
    value = _get(
        flight,
        "flight_id",
        "trajectory_id",
        "id",
        "flight_number",
        default="v6-flight",
    )
    return str(value)


def _initial_time(flight: Any) -> datetime:
    value = _get(
        flight,
        "actual_departure",
        "departure_time",
        "scheduled_departure",
        "departure_datetime",
        "timestamp_utc",
        default=None,
    )
    return _parse_timestamp(value)


def _seed_duration_minutes(distance_km: float) -> float:
    # Enough history for V5's 30-point window while remaining near departure.
    # Short routes use a shorter history so the seed does not consume the
    # whole route before V5 starts.
    if distance_km < 300:
        return 15.0
    if distance_km < 800:
        return 22.0
    return 30.0


def _airborne_profile(
    distance_km: float,
    minute: float,
) -> tuple[float, float, float, float]:
    """
    Synthetic departure profile for the 30-row V5 seed.

    Returns:
        altitude_ft, speed_kt, vertical_rate_fpm, acceleration_kt_per_sec

    The values are deliberately conservative and remain inside the V5
    hard bounds. V5 becomes authoritative after the seed window.
    """
    duration = _seed_duration_minutes(distance_km)
    x = float(np.clip(minute / duration, 0.0, 1.0))

    # Smooth climb from runway to a low departure altitude.
    altitude = 500.0 + 9500.0 * (x ** 1.25)

    # Accelerate through the departure profile.
    speed = 135.0 + 115.0 * (1.0 - math.exp(-3.2 * x))

    # Derivative-like climb profile.
    vertical_rate = 1250.0 * (1.0 - x) + 250.0

    if x >= 0.92:
        vertical_rate = 450.0 * (1.0 - x) / 0.08

    acceleration = 0.03 * math.exp(-2.5 * x)

    return (
        float(np.clip(altitude, 0.0, MAX_ALTITUDE_FT)),
        float(np.clip(speed, MIN_SPEED_KT, MAX_SPEED_KT)),
        float(np.clip(vertical_rate, -3500.0, 3500.0)),
        float(np.clip(acceleration, -0.12, 0.08)),
    )


def make_v5_seed(flight: Any, seed: int | None = None) -> pd.DataFrame:
    """
    Build the exact 30-row physical seed expected by V5.

    Required V6 flight fields:
        origin_icao / departure_icao
        destination_icao / arrival_icao
        departure timestamp

    Optional:
        flight_id / trajectory_id / id / flight_number

    Returns columns compatible with V5 FEATURES:
        latitude
        longitude
        altitude_ft
        ground_speed_kt
        vertical_rate_fpm
        acceleration_kt_per_sec
        turn_rate_deg_per_sec
        track_sin
        track_cos

    Plus V5 metadata:
        trajectory_id
        timestamp_utc
        track_deg
        destination_icao
        phase
    """
    origin = _icao(
        _get(flight, "origin_icao", "departure_icao", "origin")
    )
    destination = _icao(
        _get(flight, "destination_icao", "arrival_icao", "destination")
    )

    origin_lat, origin_lon = _airport_coordinates(origin)
    dest_lat, dest_lon = _airport_coordinates(destination)

    distance_km = _haversine_km(
        origin_lat, origin_lon, dest_lat, dest_lon
    )
    bearing = _bearing_deg(
        origin_lat, origin_lon, dest_lat, dest_lon
    )

    start_time = _initial_time(flight)
    trajectory_id = _flight_id(flight)

    rng = np.random.default_rng(seed)

    # Tiny seed variation prevents every synthetic flight from having an
    # identical first 30 rows while keeping the seed physically stable.
    bearing_offset = float(rng.normal(0.0, 1.0)) if seed is not None else 0.0
    seed_bearing = (bearing + bearing_offset) % 360.0

    rows = []
    lat, lon = origin_lat, origin_lon
    previous_speed = None
    previous_altitude = None
    previous_vrate = None

    for i in range(WINDOW):
        # Advance each observation by exactly the same ten simulated seconds
        # used by the live engine. Integrate speed and vertical rate, rather
        # than independently interpolating position and altitude.
        minute = (i * REALTIME_SAMPLE_SECONDS) / 60.0
        profile_altitude, desired_speed, vrate, _ = _airborne_profile(distance_km, minute)
        desired_speed += float(rng.normal(0.0, 1.0)) if seed is not None else 0.0
        desired_speed = float(np.clip(desired_speed, MIN_SPEED_KT, MAX_SPEED_KT))
        if previous_speed is None:
            speed = desired_speed
            altitude = profile_altitude
            acceleration = 0.0
        else:
            speed = float(np.clip(desired_speed, previous_speed - 0.12 * REALTIME_SAMPLE_SECONDS, previous_speed + 0.08 * REALTIME_SAMPLE_SECONDS))
            acceleration = (speed - previous_speed) / REALTIME_SAMPLE_SECONDS
            travelled_km = (previous_speed + speed) / 2.0 * 1.852 * REALTIME_SAMPLE_SECONDS / 3600.0
            lat, lon = _destination_point(lat, lon, seed_bearing, travelled_km)
            altitude = float(np.clip(previous_altitude + (previous_vrate + vrate) / 2.0 * REALTIME_SAMPLE_SECONDS / 60.0, 0.0, MAX_ALTITUDE_FT))
        track = seed_bearing
        previous_speed, previous_altitude, previous_vrate = speed, altitude, vrate

        rows.append(
            {
                "trajectory_id": trajectory_id,
                "timestamp_utc": start_time + timedelta(
                    seconds=i * REALTIME_SAMPLE_SECONDS
                ),
                "latitude": float(lat),
                "longitude": float(lon),
                "altitude_ft": float(
                    np.clip(altitude, 0.0, MAX_ALTITUDE_FT)
                ),
                "ground_speed_kt": float(
                    np.clip(speed, MIN_SPEED_KT, MAX_SPEED_KT)
                ),
                "track_deg": float(track),
                "vertical_rate_fpm": float(
                    np.clip(vrate, -3500.0, 3500.0)
                ),
                "acceleration_kt_per_sec": float(
                    np.clip(acceleration, -0.12, 0.08)
                ),
                "turn_rate_deg_per_sec": 0.0,
                "track_sin": math.sin(math.radians(track)),
                "track_cos": math.cos(math.radians(track)),
                "destination_icao": destination,
                "phase": "enroute",
            }
        )

    return pd.DataFrame(rows)


def generate_with_v5(
    flight: Any,
    v5_generator,
    *,
    seed: int | None = None,
    max_steps: int = 3000,
    tabpfn_interval: int = 25,
) -> tuple[pd.DataFrame, bool]:
    """
    Convenience bridge from a V6 FlightInstance to the EXISTING V5
    multimodel generator.

    Example:

        seed_df = make_v5_seed(flight, seed=42)

        trajectory, reached = generate_with_v5(
            flight,
            generate_complete_flight_v5_multimodel,
            seed=42,
        )
    """
    seed_df = make_v5_seed(flight, seed=seed)

    destination = _icao(
        _get(flight, "destination_icao", "arrival_icao", "destination")
    )
    destination_lat, destination_lon = _airport_coordinates(destination)

    trajectory, reached = v5_generator(
        seed_df,
        destination_lat,
        destination_lon,
        max_steps=max_steps,
        tabpfn_interval=tabpfn_interval,
    )

    return trajectory, reached
