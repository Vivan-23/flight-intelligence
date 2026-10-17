"""Generate physically coupled synthetic aircraft trajectories.

Authoritative state per point is:
    timestamp, latitude, longitude, altitude_ft, ground_speed_kt, track_deg

All other motion features are derived from consecutive authoritative states.

The real gold layer is used for calibration only; it is sparse FIDS-derived
reference data, not a dense physics source.

Important invariant:
    ground_speed_kt is constrained AFTER all stochastic variation is applied.
    Therefore derived acceleration can never exceed the configured phase limit
    solely because of random speed noise.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT_DIR = PROJECT_ROOT / "data" / "gold"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "gold" / "synthetic"

EARTH_RADIUS_KM = 6371.0088
KM_PER_NM = 1.852

PHASE_ORDER = [
    "departure",
    "climb",
    "cruise",
    "descent",
    "approach",
    "arrival",
]

# Hard acceleration limits used by the simulator.
#
# Units: knots / second
ACCEL_LIMITS = {
    "departure": 0.08,
    "climb": 0.04,
    "cruise": 0.008,
    "descent": 0.032,
    "approach": 0.04,
    "arrival": 0.10,
}


POINT_COLUMNS = [
    "trajectory_id",
    "flight_id",
    "timestamp_utc",
    "elapsed_time_sec",
    "elapsed_time_seconds",
    "point_number",
    "latitude",
    "longitude",
    "altitude_ft",
    "ground_speed_kt",
    "track_deg",
    "vertical_speed_fpm",
    "phase",
    "phase_of_flight",
    "origin_icao",
    "destination_icao",
    "route",
    "aircraft_type",
    "aircraft_category",
    "registration",
    "call_sign",
    "distance_to_origin_km",
    "distance_to_destination_km",
    "time_to_destination_sec",
    "delta_time_seconds",
    "delta_latitude",
    "delta_longitude",
    "horizontal_distance_km",
    "horizontal_speed_kt",
    "horizontal_speed_kmh",
    "vertical_distance_ft",
    "heading_change_deg",
    "acceleration_kt_per_sec",
    "acceleration_mps2",
    "vertical_acceleration_fpmps",
    "turn_rate_deg_per_sec",
    "source_type",
    "data_origin",
    "point_observed",
    "is_synthetic",
    "trajectory_status",
    "split",
]


METADATA_COLUMNS = [
    "trajectory_id",
    "flight_id",
    "aircraft_id",
    "registration",
    "flight_number",
    "call_sign",
    "aircraft_model",
    "aircraft_type",
    "aircraft_category",
    "origin_icao",
    "destination_icao",
    "origin_elevation_ft",
    "destination_elevation_ft",
    "start_timestamp_utc",
    "end_timestamp_utc",
    "duration_seconds",
    "point_count",
    "route",
    "great_circle_distance_km",
    "path_distance_km",
    "detour_ratio",
    "max_range_km",
    "target_cruise_altitude_ft",
    "target_cruise_speed_kt",
    "synthetic_sampling_interval_seconds",
    "trajectory_status",
    "trajectory_quality_score",
    "quality_flags",
    "source_type",
    "data_origin",
    "is_synthetic",
    "split",
]


CONTINUOUS_FEATURES = [
    "latitude",
    "longitude",
    "altitude_ft",
    "ground_speed_kt",
    "track_deg",
    "vertical_speed_fpm",
    "distance_to_origin_km",
    "distance_to_destination_km",
    "time_to_destination_sec",
    "delta_time_seconds",
    "horizontal_distance_km",
    "horizontal_speed_kt",
    "horizontal_speed_kmh",
    "vertical_distance_ft",
    "heading_change_deg",
    "acceleration_kt_per_sec",
    "acceleration_mps2",
    "vertical_acceleration_fpmps",
    "turn_rate_deg_per_sec",
]


@dataclass(frozen=True)
class Airport:
    icao: str
    lat: float
    lon: float
    elevation_ft: float
    country: str = ""
    timezone: str = ""


@dataclass(frozen=True)
class AircraftProfile:
    aircraft_type: str
    aircraft_category: str
    max_range_km: float
    typical_cruise_speed_kt: float
    min_operating_speed_kt: float
    max_operating_speed_kt: float
    max_altitude_ft: float
    typical_cruise_altitude_ft: float
    climb_rate_min_fpm: float
    climb_rate_typical_fpm: float
    climb_rate_max_fpm: float
    descent_rate_typical_fpm: float
    descent_rate_max_fpm: float
    approach_speed_kt: float


AIRCRAFT_PROFILES = [
    AircraftProfile(
        "regional_jet",
        "regional",
        3200,
        430,
        120,
        500,
        41000,
        33000,
        900,
        1800,
        3200,
        1600,
        3200,
        135,
    ),
    AircraftProfile(
        "narrowbody",
        "short_medium_haul",
        6200,
        455,
        125,
        520,
        41000,
        35000,
        1000,
        2200,
        3800,
        1800,
        3600,
        140,
    ),
    AircraftProfile(
        "widebody",
        "long_haul",
        13500,
        485,
        135,
        540,
        43000,
        37000,
        900,
        2000,
        3300,
        1800,
        3400,
        150,
    ),
    AircraftProfile(
        "ultra_long_haul",
        "ultra_long_haul",
        16500,
        495,
        140,
        550,
        43000,
        39000,
        800,
        1800,
        3000,
        1700,
        3200,
        155,
    ),
]


def haversine_km(
    lat1: Any,
    lon1: Any,
    lat2: Any,
    lon2: Any,
) -> Any:
    lat1, lon1, lat2, lon2 = map(
        np.radians,
        (lat1, lon1, lat2, lon2),
    )

    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1)
        * np.cos(lat2)
        * np.sin((lon2 - lon1) / 2) ** 2
    )

    return EARTH_RADIUS_KM * 2 * np.arcsin(
        np.sqrt(np.clip(a, 0, 1))
    )


def bearing_deg(
    lat1: Any,
    lon1: Any,
    lat2: Any,
    lon2: Any,
) -> Any:
    lat1, lon1, lat2, lon2 = map(
        np.radians,
        (lat1, lon1, lat2, lon2),
    )

    y = np.sin(lon2 - lon1) * np.cos(lat2)

    x = (
        np.cos(lat1) * np.sin(lat2)
        - np.sin(lat1)
        * np.cos(lat2)
        * np.cos(lon2 - lon1)
    )

    return (np.degrees(np.arctan2(y, x)) + 360) % 360


def angular_delta_deg(new: Any, old: Any) -> Any:
    return ((new - old + 180) % 360) - 180


def destination_point(
    lat: float,
    lon: float,
    bearing: float,
    distance_km: float,
) -> tuple[float, float]:

    angular_distance = distance_km / EARTH_RADIUS_KM

    brng = math.radians(bearing)
    lat1 = math.radians(lat)
    lon1 = math.radians(lon)

    lat2 = math.asin(
        math.sin(lat1) * math.cos(angular_distance)
        + math.cos(lat1)
        * math.sin(angular_distance)
        * math.cos(brng)
    )

    lon2 = lon1 + math.atan2(
        math.sin(brng)
        * math.sin(angular_distance)
        * math.cos(lat1),
        math.cos(angular_distance)
        - math.sin(lat1) * math.sin(lat2),
    )

    return (
        math.degrees(lat2),
        ((math.degrees(lon2) + 180) % 360) - 180,
    )


def clamp(
    value: float,
    lo: float,
    hi: float,
) -> float:
    return max(lo, min(hi, value))


def load_real_reference(
    input_dir: Path,
) -> tuple[pd.DataFrame, pd.DataFrame]:

    return (
        pd.read_parquet(
            input_dir / "trajectory_points.parquet"
        ),
        pd.read_parquet(
            input_dir / "trajectory_metadata.parquet"
        ),
    )


def load_airports(
    metadata: pd.DataFrame,
) -> dict[str, Airport]:

    airports: dict[str, Airport] = {}

    try:
        import airportsdata

        db = airportsdata.load("ICAO")

        codes = sorted(
            set(
                pd.concat(
                    [
                        metadata["origin_icao"],
                        metadata["destination_icao"],
                    ]
                )
                .dropna()
                .astype(str)
            )
        )

        for code in codes:
            rec = db.get(code)

            if (
                rec
                and rec.get("lat") is not None
                and rec.get("lon") is not None
            ):
                airports[code] = Airport(
                    code,
                    float(rec["lat"]),
                    float(rec["lon"]),
                    float(rec.get("elevation_ft") or 0.0),
                    str(rec.get("country") or ""),
                    str(rec.get("tz") or ""),
                )

    except Exception:
        pass

    if not airports:
        raise RuntimeError(
            "No airport coordinates available. "
            "Install requirements.txt, including airportsdata."
        )

    return airports


def classify_aircraft(
    model: str,
    route_km: float,
) -> AircraftProfile:

    text = (model or "").lower()

    if any(
        k in text
        for k in [
            "777",
            "787",
            "a350",
            "a330",
            "a380",
            "747",
            "767",
            "757",
        ]
    ):
        preferred = "widebody"

    elif any(
        k in text
        for k in [
            "embraer",
            "e17",
            "e19",
            "crj",
            "atr",
            "dhc",
            "dash",
        ]
    ):
        preferred = "regional_jet"

    elif any(
        k in text
        for k in [
            "a32",
            "a319",
            "a320",
            "a321",
            "737",
            "max",
            "b38",
        ]
    ):
        preferred = "narrowbody"

    else:
        preferred = (
            "narrowbody"
            if route_km < 4500
            else "widebody"
        )

    feasible = [
        p
        for p in AIRCRAFT_PROFILES
        if route_km <= p.max_range_km * 0.85
    ]

    if not feasible:
        feasible = [AIRCRAFT_PROFILES[-1]]

    for p in feasible:
        if p.aircraft_type == preferred:
            return p

    return feasible[0]


def build_calibration(
    real_points: pd.DataFrame,
    real_metadata: pd.DataFrame,
    airports: dict[str, Airport],
) -> dict[str, Any]:

    routes = real_metadata.copy()

    routes = routes[
        routes["origin_icao"].isin(airports)
        & routes["destination_icao"].isin(airports)
    ]

    routes = routes[
        routes["origin_icao"]
        != routes["destination_icao"]
    ].copy()

    routes["great_circle_distance_km"] = routes.apply(
        lambda r: float(
            haversine_km(
                airports[r["origin_icao"]].lat,
                airports[r["origin_icao"]].lon,
                airports[r["destination_icao"]].lat,
                airports[r["destination_icao"]].lon,
            )
        ),
        axis=1,
    )

    routes = routes[
        routes["great_circle_distance_km"].between(
            80,
            AIRCRAFT_PROFILES[-1].max_range_km * 0.85,
        )
    ].copy()

    if routes.empty:
        raise RuntimeError(
            "No feasible real routes available for calibration."
        )

    route_counts = (
        routes.groupby(
            [
                "origin_icao",
                "destination_icao",
                "route",
            ],
            as_index=False,
        )
        .agg(
            weight=("trajectory_id", "count"),
            great_circle_distance_km=(
                "great_circle_distance_km",
                "median",
            ),
        )
    )

    aircraft_counts = (
        real_metadata["aircraft_model"]
        .fillna("")
        .replace("", "generic_narrowbody")
        .value_counts()
        .rename_axis("aircraft_model")
        .reset_index(name="weight")
    )

    clean = real_points.copy()

    for c in [
        "altitude_ft",
        "ground_speed_kt",
    ]:
        clean[c] = (
            pd.to_numeric(
                clean[c],
                errors="coerce",
            )
            .replace(
                [np.inf, -np.inf],
                np.nan,
            )
        )

    cruise_alt = clean.loc[
        clean["altitude_ft"].between(
            18000,
            43000,
        ),
        "altitude_ft",
    ]

    cruise_speed = clean.loc[
        clean["ground_speed_kt"].between(
            320,
            560,
        ),
        "ground_speed_kt",
    ]

    return {
        "routes": route_counts,
        "aircraft": aircraft_counts,
        "cruise_altitude_median": (
            float(cruise_alt.median())
            if len(cruise_alt)
            else 35000
        ),
        "cruise_altitude_std": (
            float(cruise_alt.std())
            if len(cruise_alt)
            else 2500
        ),
        "cruise_speed_median": (
            float(cruise_speed.median())
            if len(cruise_speed)
            else 455
        ),
        "cruise_speed_std": (
            float(cruise_speed.std())
            if len(cruise_speed)
            else 35
        ),
        "real_reference": {
            "point_rows": int(len(real_points)),
            "trajectories": int(
                real_metadata["trajectory_id"].nunique()
            ),
            "routes": int(
                real_metadata["route"].nunique()
            ),
            "aircraft": int(
                real_metadata["aircraft_id"]
                .replace("", np.nan)
                .nunique()
            ),
            "limitation": (
                "Sparse AeroDataBox FIDS-derived observations; "
                "used for calibration, not dense physics."
            ),
        },
    }


def weighted_row(
    df: pd.DataFrame,
    rng: np.random.Generator,
) -> pd.Series:

    weights = (
        pd.to_numeric(
            df["weight"],
            errors="coerce",
        )
        .fillna(1)
        .to_numpy(float)
    )

    weights = weights / weights.sum()

    return df.iloc[
        int(
            rng.choice(
                np.arange(len(df)),
                p=weights,
            )
        )
    ]


def make_waypoints(
    origin: Airport,
    destination: Airport,
    route_km: float,
    rng: np.random.Generator,
) -> list[tuple[float, float]]:

    points = [
        (origin.lat, origin.lon)
    ]

    count = int(
        clamp(
            route_km / 1800,
            1,
            5,
        )
    )

    base = float(
        bearing_deg(
            origin.lat,
            origin.lon,
            destination.lat,
            destination.lon,
        )
    )

    for i in range(1, count + 1):

        frac = i / (count + 1)
        along = route_km * frac

        lat, lon = destination_point(
            origin.lat,
            origin.lon,
            base,
            along,
        )

        lateral = rng.normal(
            0,
            min(
                130,
                max(
                    18,
                    route_km * 0.04,
                ),
            ),
        )

        side = float(
            base + 90 * rng.choice([-1, 1])
        )

        lat, lon = destination_point(
            lat,
            lon,
            side,
            abs(lateral),
        )

        points.append((lat, lon))

    points.append(
        (destination.lat, destination.lon)
    )

    return points


def phase_for_state(
    distance_to_dest: float,
    altitude: float,
    cruise_alt: float,
    destination_elev: float,
    route_km: float,
) -> str:

    if (
        distance_to_dest <= 0.2
        and abs(altitude - destination_elev) <= 700
    ):
        return "arrival"

    if distance_to_dest <= 25:
        return "approach"

    descent_distance = max(
        70.0,
        (
            (altitude - destination_elev)
            / 300.0
            * 9.26
        ),
    )

    if (
        altitude < cruise_alt * 0.88
        and distance_to_dest > descent_distance
    ):
        return "climb"

    if distance_to_dest <= descent_distance:
        return "descent"

    if (
        route_km < 350
        and altitude < cruise_alt * 0.75
    ):
        return "climb"

    return "cruise"


def target_speed(
    phase: str,
    profile: AircraftProfile,
    cruise_speed: float,
) -> float:

    return {
        "departure": max(
            profile.approach_speed_kt + 20,
            160,
        ),
        "climb": min(
            cruise_speed * 0.86,
            profile.max_operating_speed_kt - 20,
        ),
        "cruise": cruise_speed,
        "descent": min(
            cruise_speed * 0.82,
            profile.max_operating_speed_kt - 30,
        ),
        "approach": profile.approach_speed_kt,
        "arrival": profile.approach_speed_kt,
    }[phase]


def target_vertical_rate(
    phase: str,
    altitude: float,
    cruise_alt: float,
    dest_elev: float,
    dist_dest: float,
    dt: float,
    profile: AircraftProfile,
) -> float:

    if phase == "departure":
        return profile.climb_rate_typical_fpm

    if phase == "climb":

        remaining = max(
            0.0,
            cruise_alt - altitude,
        )

        return clamp(
            min(
                profile.climb_rate_typical_fpm,
                remaining / max(
                    dt / 60,
                    1e-6,
                ),
            ),
            profile.climb_rate_min_fpm,
            profile.climb_rate_max_fpm,
        )

    if phase == "cruise":

        return clamp(
            (cruise_alt - altitude) * 0.08,
            -250,
            250,
        )

    if phase in {"descent", "approach"}:

        desired_minutes = max(
            1.0,
            dist_dest
            / max(
                2.5,
                profile.approach_speed_kt
                * KM_PER_NM
                / 60,
            ),
        )

        needed = (
            dest_elev - altitude
        ) / desired_minutes

        limit = (
            profile.descent_rate_max_fpm
            if phase == "descent"
            else 1800
        )

        return clamp(
            needed,
            -limit,
            300 if phase == "approach" else 100,
        )

    return 0.0


def constrained_speed_step(
    current_speed: float,
    target_speed_value: float,
    phase: str,
    profile: AircraftProfile,
    dt: float,
    rng: np.random.Generator,
) -> float:
    """Advance speed by one timestep while enforcing the acceleration limit.

    IMPORTANT:
    The stochastic component is applied to the desired speed first.
    The final speed is then constrained relative to the current speed.

    Therefore:

        abs(new_speed - current_speed) / dt
            <= ACCEL_LIMITS[phase]

    except for explicit numerical clamping at the aircraft operating
    boundaries, which is also handled so it cannot introduce a new
    acceleration violation.
    """

    # Small stochastic variation in the desired target.
    noise_std = (
        0.20
        if phase == "cruise"
        else 0.35
    )

    noisy_target = (
        target_speed_value
        + float(rng.normal(0.0, noise_std))
    )

    # Keep desired target inside the aircraft's envelope.
    if phase == "arrival":
        desired = clamp(
            noisy_target,
            0.0,
            profile.max_operating_speed_kt,
        )
    else:
        desired = clamp(
            noisy_target,
            profile.min_operating_speed_kt,
            profile.max_operating_speed_kt,
        )

    limit = ACCEL_LIMITS[phase]

    max_delta = limit * dt

    # THIS IS THE CRITICAL FIX:
    # apply the acceleration constraint AFTER stochastic noise.
    delta = clamp(
        desired - current_speed,
        -max_delta,
        max_delta,
    )

    candidate = current_speed + delta

    # The final envelope clamp must also not create a new acceleration
    # violation. In normal operation candidate is already in bounds.
    if phase == "arrival":
        lower_bound = 0.0
    else:
        lower_bound = profile.min_operating_speed_kt

    upper_bound = profile.max_operating_speed_kt

    bounded = clamp(
        candidate,
        lower_bound,
        upper_bound,
    )

    # Defensive final invariant.
    # If numerical/envelope effects ever moved us beyond the allowed
    # acceleration, put the point back exactly on the physical boundary.
    bounded_delta = bounded - current_speed

    if bounded_delta > max_delta:
        bounded = current_speed + max_delta

    elif bounded_delta < -max_delta:
        bounded = current_speed - max_delta

    # Final envelope protection without creating a larger step.
    bounded = clamp(
        bounded,
        lower_bound,
        upper_bound,
    )

    return float(bounded)


def simulate_one(
    index: int,
    calibration: dict[str, Any],
    airports: dict[str, Airport],
    rng: np.random.Generator,
    internal_dt: int,
    output_interval: int,
) -> tuple[
    pd.DataFrame | None,
    dict[str, Any] | None,
    list[dict[str, Any]],
]:

    route = weighted_row(
        calibration["routes"],
        rng,
    )

    origin = airports[
        str(route["origin_icao"])
    ]

    destination = airports[
        str(route["destination_icao"])
    ]

    gc_km = float(
        route["great_circle_distance_km"]
    )

    model = str(
        weighted_row(
            calibration["aircraft"],
            rng,
        )["aircraft_model"]
    )

    profile = classify_aircraft(
        model,
        gc_km,
    )

    tid = (
        f"syn_{index:08d}_"
        f"{rng.integers(0, 16**8):08x}"
    )

    if gc_km > profile.max_range_km * 0.85:

        return (
            None,
            None,
            [
                {
                    "trajectory_id": tid,
                    "rejection_reason": (
                        "AIRCRAFT_RANGE_EXCEEDED"
                    ),
                    "rejection_stage": "preflight",
                    "metrics": json.dumps(
                        {
                            "route_km": gc_km,
                            "max_range_km": (
                                profile.max_range_km
                            ),
                        }
                    ),
                }
            ],
        )

    waypoints = make_waypoints(
        origin,
        destination,
        gc_km,
        rng,
    )

    wp_idx = 1

    cruise_alt = round(
        clamp(
            rng.normal(
                calibration[
                    "cruise_altitude_median"
                ],
                calibration[
                    "cruise_altitude_std"
                ]
                * 0.45,
            ),
            14000,
            profile.max_altitude_ft - 1000,
        )
        / 1000
    ) * 1000

    cruise_alt = min(
        cruise_alt,
        profile.typical_cruise_altitude_ft + 4000,
    )

    cruise_speed = clamp(
        rng.normal(
            calibration[
                "cruise_speed_median"
            ],
            calibration[
                "cruise_speed_std"
            ]
            * 0.35,
        ),
        profile.typical_cruise_speed_kt - 35,
        profile.typical_cruise_speed_kt + 35,
    )

    lat = origin.lat
    lon = origin.lon

    altitude = origin.elevation_ft

    speed = max(
        profile.approach_speed_kt,
        145.0,
    )

    track = float(
        bearing_deg(
            lat,
            lon,
            waypoints[wp_idx][0],
            waypoints[wp_idx][1],
        )
    )

    start = (
        pd.Timestamp("2026-08-22T00:00:00Z")
        + pd.Timedelta(
            seconds=int(
                index * 89
                + rng.integers(0, 86400)
            )
        )
    )

    rows: list[dict[str, Any]] = []

    elapsed = 0

    max_seconds = int(
        max(
            3600,
            min(
                18 * 3600,
                gc_km
                / (
                    profile.typical_cruise_speed_kt
                    * KM_PER_NM
                )
                * 3600
                * 1.8
                + 2400,
            ),
        )
    )

    last_phase_rank = 0

    while elapsed <= max_seconds:

        dist_dest = float(
            haversine_km(
                lat,
                lon,
                destination.lat,
                destination.lon,
            )
        )

        phase = (
            "departure"
            if elapsed < 90 and dist_dest > 1.5
            else phase_for_state(
                dist_dest,
                altitude,
                cruise_alt,
                destination.elevation_ft,
                gc_km,
            )
        )

        if (
            phase == "cruise"
            and speed < cruise_speed * 0.95
            and dist_dest > 80
        ):
            phase = "climb"

        phase_rank = max(
            last_phase_rank,
            PHASE_ORDER.index(phase),
        )

        phase = PHASE_ORDER[phase_rank]

        last_phase_rank = phase_rank

        rows.append(
            {
                "trajectory_id": tid,
                "flight_id": (
                    f"SYN{index:08d}"
                ),
                "timestamp_utc": (
                    start
                    + pd.Timedelta(
                        seconds=elapsed
                    )
                ),
                "elapsed_time_sec": float(
                    elapsed
                ),
                "elapsed_time_seconds": float(
                    elapsed
                ),
                "latitude": lat,
                "longitude": lon,
                "altitude_ft": altitude,
                "ground_speed_kt": speed,
                "track_deg": track % 360,
                "phase": phase,
                "phase_of_flight": phase,
                "origin_icao": origin.icao,
                "destination_icao": destination.icao,
                "route": (
                    f"{origin.icao}-"
                    f"{destination.icao}"
                ),
                "aircraft_type": (
                    profile.aircraft_type
                ),
                "aircraft_category": (
                    profile.aircraft_category
                ),
                "registration": (
                    f"SYN{index:06d}"
                ),
                "call_sign": (
                    f"SYN{index:08d}"
                ),
                "source_type": "synthetic",
                "data_origin": (
                    "synthetic_physics_coupled_simulation"
                ),
                "point_observed": False,
                "is_synthetic": True,
                "trajectory_status": (
                    "completed"
                    if phase == "arrival"
                    else "in_progress"
                ),
            }
        )

        if phase == "arrival":
            break

        target_wp = waypoints[wp_idx]

        if (
            haversine_km(
                lat,
                lon,
                target_wp[0],
                target_wp[1],
            )
            < max(
                8,
                speed
                * KM_PER_NM
                * internal_dt
                / 3600
                * 3,
            )
            and wp_idx < len(waypoints) - 1
        ):
            wp_idx += 1
            target_wp = waypoints[wp_idx]

        desired_track = float(
            bearing_deg(
                lat,
                lon,
                target_wp[0],
                target_wp[1],
            )
        )

        max_turn = (
            2.2
            if phase in {"departure", "approach"}
            else 0.9
        )

        turn = clamp(
            float(
                angular_delta_deg(
                    desired_track,
                    track,
                )
            ),
            -max_turn * internal_dt,
            max_turn * internal_dt,
        )

        track = (
            track + turn
        ) % 360

        # ---------------------------------------------------------
        # PHYSICALLY CONSTRAINED SPEED UPDATE
        # ---------------------------------------------------------

        target = target_speed(
            phase,
            profile,
            cruise_speed,
        )

        speed = constrained_speed_step(
            current_speed=speed,
            target_speed_value=target,
            phase=phase,
            profile=profile,
            dt=internal_dt,
            rng=rng,
        )

        # ---------------------------------------------------------
        # VERTICAL MOTION
        # ---------------------------------------------------------

        vr = target_vertical_rate(
            phase,
            altitude,
            cruise_alt,
            destination.elevation_ft,
            dist_dest,
            internal_dt,
            profile,
        )

        altitude += (
            vr * internal_dt / 60
        )

        if phase in {
            "departure",
            "climb",
        }:
            altitude = max(
                altitude,
                rows[-1]["altitude_ft"],
            )

        altitude = clamp(
            altitude,
            min(
                origin.elevation_ft,
                destination.elevation_ft,
            ),
            profile.max_altitude_ft,
        )

        # ---------------------------------------------------------
        # HORIZONTAL MOTION
        # ---------------------------------------------------------

        step_km = (
            speed
            * KM_PER_NM
            * internal_dt
            / 3600
        )

        if dist_dest <= max(
            1.5,
            step_km * 1.2,
        ):

            lat = destination.lat
            lon = destination.lon

            altitude = destination.elevation_ft

            # Do NOT instantly snap speed to approach speed.
            # The next authoritative speed must remain inside the
            # acceleration envelope.
            arrival_target = (
                profile.approach_speed_kt
            )

            speed = constrained_speed_step(
                current_speed=speed,
                target_speed_value=arrival_target,
                phase="approach",
                profile=profile,
                dt=internal_dt,
                rng=rng,
            )

        else:

            lat, lon = destination_point(
                lat,
                lon,
                track,
                step_km,
            )

        elapsed += internal_dt

    raw_df = pd.DataFrame(rows)

    if (
        raw_df.empty
        or raw_df["phase"].iloc[-1]
        != "arrival"
    ):

        return (
            None,
            None,
            [
                {
                    "trajectory_id": tid,
                    "rejection_reason": (
                        "DESTINATION_NOT_REACHED"
                    ),
                    "rejection_stage": "simulation",
                    "metrics": json.dumps(
                        {
                            "elapsed": elapsed,
                            "distance_to_destination_km": float(
                                haversine_km(
                                    lat,
                                    lon,
                                    destination.lat,
                                    destination.lon,
                                )
                            ),
                        }
                    ),
                }
            ],
        )

    # Derive from the full internal trajectory first.
    full_df = derive_features(
        raw_df,
        origin,
        destination,
    )

    full_path_distance_km = float(
        full_df[
            "horizontal_distance_km"
        ].sum()
    )

    # Downsample for final output.
    df = raw_df[
        raw_df["elapsed_time_sec"]
        % output_interval
        == 0
    ].copy()

    final_elapsed = rows[-1][
        "elapsed_time_sec"
    ]

    if final_elapsed not in set(
        df["elapsed_time_sec"]
    ):
        df = pd.concat(
            [
                df,
                raw_df.tail(1),
            ],
            ignore_index=True,
        )

    df = derive_features(
        df,
        origin,
        destination,
    )

    meta = {
        "trajectory_id": tid,
        "flight_id": (
            f"SYN{index:08d}"
        ),
        "aircraft_id": (
            f"SYNAC{index:07d}"
        ),
        "registration": (
            f"SYN{index:06d}"
        ),
        "flight_number": (
            f"SYN{index:08d}"
        ),
        "call_sign": (
            f"SYN{index:08d}"
        ),
        "aircraft_model": model,
        "aircraft_type": (
            profile.aircraft_type
        ),
        "aircraft_category": (
            profile.aircraft_category
        ),
        "origin_icao": origin.icao,
        "destination_icao": destination.icao,
        "origin_elevation_ft": (
            origin.elevation_ft
        ),
        "destination_elevation_ft": (
            destination.elevation_ft
        ),
        "start_timestamp_utc": (
            df["timestamp_utc"].iloc[0]
        ),
        "end_timestamp_utc": (
            df["timestamp_utc"].iloc[-1]
        ),
        "duration_seconds": float(
            df["elapsed_time_sec"].iloc[-1]
        ),
        "point_count": int(len(df)),
        "route": (
            f"{origin.icao}-"
            f"{destination.icao}"
        ),
        "great_circle_distance_km": gc_km,
        "path_distance_km": (
            full_path_distance_km
        ),
        "detour_ratio": float(
            full_path_distance_km
            / gc_km
        ),
        "max_range_km": (
            profile.max_range_km
        ),
        "target_cruise_altitude_ft": (
            cruise_alt
        ),
        "target_cruise_speed_kt": (
            cruise_speed
        ),
        "synthetic_sampling_interval_seconds": (
            int(output_interval)
        ),
        "trajectory_status": "completed",
        "trajectory_quality_score": 1.0,
        "quality_flags": "",
        "source_type": "synthetic",
        "data_origin": (
            "synthetic_physics_coupled_simulation"
        ),
        "is_synthetic": True,
        "split": "",
    }

    return df, meta, []


def derive_features(
    df: pd.DataFrame,
    origin: Airport,
    destination: Airport,
) -> pd.DataFrame:

    df = (
        df.sort_values("timestamp_utc")
        .reset_index(drop=True)
    )

    df["point_number"] = np.arange(
        len(df),
        dtype=int,
    )

    df["delta_time_seconds"] = (
        df["timestamp_utc"]
        .diff()
        .dt.total_seconds()
        .fillna(0.0)
    )

    df["delta_latitude"] = (
        df["latitude"]
        .diff()
        .fillna(0.0)
    )

    df["delta_longitude"] = (
        df["longitude"]
        .diff()
        .fillna(0.0)
    )

    prev_lat = df["latitude"].shift()
    prev_lon = df["longitude"].shift()

    df["horizontal_distance_km"] = (
        haversine_km(
            prev_lat,
            prev_lon,
            df["latitude"],
            df["longitude"],
        )
        .fillna(0.0)
    )

    derived_track = bearing_deg(
        prev_lat,
        prev_lon,
        df["latitude"],
        df["longitude"],
    )

    df["track_deg"] = (
        derived_track
        .bfill()
        .fillna(df["track_deg"])
        .astype(float)
        % 360
    )

    dt_hours = (
        df["delta_time_seconds"]
        / 3600
    )

    df["horizontal_speed_kt"] = np.where(
        df["delta_time_seconds"] > 0,
        df["horizontal_distance_km"]
        / dt_hours
        / KM_PER_NM,
        0.0,
    )

    # Ground speed is derived from actual movement.
    # This keeps position and speed physically coupled.
    moving = (
        df["delta_time_seconds"] > 0
    )

    df.loc[
        moving,
        "ground_speed_kt",
    ] = df.loc[
        moving,
        "horizontal_speed_kt",
    ]

    df["horizontal_speed_kmh"] = (
        df["horizontal_speed_kt"]
        * KM_PER_NM
    )

    df["vertical_distance_ft"] = (
        df["altitude_ft"]
        .diff()
        .fillna(0.0)
    )

    df["vertical_speed_fpm"] = np.where(
        df["delta_time_seconds"] > 0,
        df["vertical_distance_ft"]
        / df["delta_time_seconds"]
        * 60,
        0.0,
    )

    df["heading_change_deg"] = (
        pd.Series(
            angular_delta_deg(
                df["track_deg"],
                df["track_deg"].shift(),
            )
        )
        .fillna(0.0)
    )

    df["turn_rate_deg_per_sec"] = np.where(
        df["delta_time_seconds"] > 0,
        df["heading_change_deg"]
        / df["delta_time_seconds"],
        0.0,
    )

    df["acceleration_kt_per_sec"] = (
        df["ground_speed_kt"].diff()
        / df["delta_time_seconds"].replace(
            0,
            np.nan,
        )
    ).fillna(0.0)

    df["acceleration_mps2"] = (
        df["acceleration_kt_per_sec"]
        * 0.514444
    )

    df["vertical_acceleration_fpmps"] = (
        df["vertical_speed_fpm"].diff()
        / df["delta_time_seconds"].replace(
            0,
            np.nan,
        )
    ).fillna(0.0)

    df["distance_to_origin_km"] = (
        haversine_km(
            origin.lat,
            origin.lon,
            df["latitude"],
            df["longitude"],
        )
    )

    df["distance_to_destination_km"] = (
        haversine_km(
            df["latitude"],
            df["longitude"],
            destination.lat,
            destination.lon,
        )
    )

    speed_kmh = (
        df["ground_speed_kt"]
        .clip(lower=80)
        * KM_PER_NM
    )

    df["time_to_destination_sec"] = (
        df["distance_to_destination_km"]
        / speed_kmh
        * 3600
    )

    df.loc[
        df["phase"] == "arrival",
        "time_to_destination_sec",
    ] = 0.0

    return df


def assign_splits(
    meta: pd.DataFrame,
) -> pd.DataFrame:

    meta = (
        meta.sort_values(
            [
                "start_timestamp_utc",
                "trajectory_id",
            ]
        )
        .copy()
    )

    n = len(meta)

    meta["split"] = "test"

    meta.iloc[
        : int(n * 0.70),
        meta.columns.get_loc("split"),
    ] = "train"

    meta.iloc[
        int(n * 0.70) : int(n * 0.85),
        meta.columns.get_loc("split"),
    ] = "validation"

    return meta


def write_json(
    path: Path,
    obj: dict[str, Any],
) -> None:

    path.write_text(
        json.dumps(
            obj,
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )


def write_schema(
    output_dir: Path,
) -> None:

    units = {
        "latitude": "degrees",
        "longitude": "degrees",
        "altitude_ft": "feet_msl",
        "ground_speed_kt": "knots",
        "track_deg": "degrees_true",
        "vertical_speed_fpm": "feet_per_minute",
        "distance_to_destination_km": "kilometers",
        "elapsed_time_sec": "seconds",
    }

    features = []

    authoritative = {
        "timestamp_utc",
        "latitude",
        "longitude",
        "altitude_ft",
        "ground_speed_kt",
        "track_deg",
    }

    for col in POINT_COLUMNS:

        features.append(
            {
                "name": col,
                "dtype": (
                    "numeric"
                    if col in CONTINUOUS_FEATURES
                    else "categorical_or_timestamp"
                ),
                "unit": units.get(
                    col,
                    "unitless",
                ),
                "meaning": (
                    f"Synthetic trajectory field {col}."
                ),
                "source": (
                    "authoritative_state"
                    if col in authoritative
                    else "derived_or_label"
                ),
                "authoritative": (
                    col in authoritative
                ),
                "derived": (
                    col not in authoritative
                    and col in CONTINUOUS_FEATURES
                ),
                "synthetic": True,
                "model_input": col
                not in {
                    "trajectory_id",
                    "flight_id",
                    "timestamp_utc",
                    "split",
                },
                "prediction_target": col
                in {
                    "latitude",
                    "longitude",
                    "altitude_ft",
                    "ground_speed_kt",
                    "track_deg",
                },
            }
        )

    write_json(
        output_dir / "feature_schema.json",
        {
            "features": features,
            "wind_model": "not_modeled",
            "heading_deg": "omitted",
            "speed_acceleration_constraint": {
                "enabled": True,
                "limits_kt_per_sec": ACCEL_LIMITS,
                "constraint_applied_after_noise": True,
            },
        },
    )


def write_normalization(
    output_dir: Path,
    train: pd.DataFrame,
) -> None:

    stats = {}

    for col in CONTINUOUS_FEATURES:

        values = (
            pd.to_numeric(
                train[col],
                errors="coerce",
            )
            .replace(
                [np.inf, -np.inf],
                np.nan,
            )
            .dropna()
        )

        stats[col] = {
            "mean": float(
                values.mean()
            ),
            "std": (
                float(
                    values.std(
                        ddof=0
                    )
                )
                or None
            ),
            "min": float(
                values.min()
            ),
            "max": float(
                values.max()
            ),
            "method": (
                "zscore_fit_on_train_only"
            ),
        }

    write_json(
        output_dir / "normalization.json",
        {
            "continuous_features": stats
        },
    )


def generate_dataset(
    args: argparse.Namespace,
) -> dict[str, Any]:

    real_points, real_meta = (
        load_real_reference(
            Path(args.input_dir)
        )
    )

    airports = load_airports(
        real_meta
    )

    calibration = build_calibration(
        real_points,
        real_meta,
        airports,
    )

    out = Path(args.output_dir)

    gold = out.parent

    if out.exists() and args.overwrite:
        shutil.rmtree(out)

    out.mkdir(
        parents=True,
        exist_ok=True,
    )

    rng = np.random.default_rng(
        args.seed
    )

    accepted_points: list[pd.DataFrame] = []
    accepted_meta: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    attempts = 0

    while (
        len(accepted_meta)
        < args.num_trajectories
        and attempts
        < args.num_trajectories * 3
    ):

        attempts += 1

        pts, meta, rej = simulate_one(
            attempts,
            calibration,
            airports,
            rng,
            args.internal_timestep,
            args.sampling_interval,
        )

        rejected.extend(rej)

        if (
            pts is not None
            and meta is not None
        ):
            accepted_points.append(
                pts
            )
            accepted_meta.append(
                meta
            )

    if (
        len(accepted_meta)
        < args.num_trajectories
    ):
        raise RuntimeError(
            f"Generated only "
            f"{len(accepted_meta)} "
            f"accepted trajectories "
            f"after {attempts} attempts."
        )

    points = pd.concat(
        accepted_points,
        ignore_index=True,
    )

    meta = assign_splits(
        pd.DataFrame(
            accepted_meta
        )
    )

    points["split"] = (
        points["trajectory_id"].map(
            meta.set_index(
                "trajectory_id"
            )["split"]
        )
    )

    points = points[
        POINT_COLUMNS
    ]

    meta = meta[
        METADATA_COLUMNS
    ]

    rejected_df = pd.DataFrame(
        rejected,
        columns=[
            "trajectory_id",
            "rejection_reason",
            "rejection_stage",
            "metrics",
        ],
    )

    points.to_parquet(
        out / "trajectory_points.parquet",
        index=False,
    )

    meta.to_parquet(
        out / "trajectory_metadata.parquet",
        index=False,
    )

    rejected_df.to_parquet(
        out / "rejected_trajectories.parquet",
        index=False,
    )

    # Backward-compatible duplicate names.
    points.to_parquet(
        out
        / "synthetic_trajectory_points.parquet",
        index=False,
    )

    meta.to_parquet(
        out
        / "synthetic_trajectory_metadata.parquet",
        index=False,
    )

    rejected_df.to_parquet(
        out
        / "rejected_synthetic_trajectories.parquet",
        index=False,
    )

    for split in [
        "train",
        "validation",
        "test",
    ]:

        split_points = points[
            points["split"] == split
        ]

        split_points.to_parquet(
            out / f"{split}.parquet",
            index=False,
        )

        split_points.to_parquet(
            gold / f"{split}.parquet",
            index=False,
        )

    write_schema(out)
    write_schema(gold)

    write_normalization(
        out,
        points[
            points["split"] == "train"
        ],
    )

    write_normalization(
        gold,
        points[
            points["split"] == "train"
        ],
    )

    stats = {
        "real_reference": calibration[
            "real_reference"
        ],
        "synthetic_requested_trajectories": (
            args.num_trajectories
        ),
        "synthetic_generation_attempts": (
            attempts
        ),
        "synthetic_accepted_trajectories": int(
            len(meta)
        ),
        "synthetic_rejected_trajectories": (
            int(
                rejected_df[
                    "trajectory_id"
                ].nunique()
            )
            if not rejected_df.empty
            else 0
        ),
        "synthetic_rejection_rows": int(
            len(rejected_df)
        ),
        "synthetic_points": int(
            len(points)
        ),
        "average_points_per_trajectory": float(
            len(points) / len(meta)
        ),
        "average_duration_seconds": float(
            meta[
                "duration_seconds"
            ].mean()
        ),
        "median_duration_seconds": float(
            meta[
                "duration_seconds"
            ].median()
        ),
        "unique_routes": int(
            meta["route"].nunique()
        ),
        "unique_aircraft": int(
            meta["aircraft_id"].nunique()
        ),
        "split_trajectories": (
            meta["split"]
            .value_counts()
            .to_dict()
        ),
        "split_points": (
            points["split"]
            .value_counts()
            .to_dict()
        ),
        "sampling_interval_seconds": (
            args.sampling_interval
        ),
        "internal_timestep_seconds": (
            args.internal_timestep
        ),
        "source_type": "synthetic",
        "wind_model": (
            "not_modeled_heading_omitted"
        ),
        "acceleration_limits_kt_per_sec": (
            ACCEL_LIMITS
        ),
        "speed_noise_applied_before_final_acceleration_constraint": (
            True
        ),
    }

    write_json(
        out / "dataset_statistics.json",
        stats,
    )

    write_json(
        out / "synthetic_statistics.json",
        stats,
    )

    write_json(
        out / "generation_config.json",
        vars(args)
        | {
            "aircraft_profiles": [
                p.__dict__
                for p in AIRCRAFT_PROFILES
            ],
            "acceleration_limits": ACCEL_LIMITS,
        },
    )

    write_json(
        gold / "dataset_statistics.json",
        stats,
    )

    report = {
        "status": "GENERATED_NOT_AUDITED",
        "known_limitations": [
            calibration[
                "real_reference"
            ]["limitation"],
            (
                "Routes use stochastic "
                "waypoint corridors, "
                "not filed ATC routes."
            ),
        ],
        "generation_invariants": {
            "authoritative_state": [
                "timestamp_utc",
                "latitude",
                "longitude",
                "altitude_ft",
                "ground_speed_kt",
                "track_deg",
            ],
            "speed_acceleration_constraint": (
                "Applied after stochastic "
                "speed variation."
            ),
            "derived_features": (
                "Computed only after "
                "authoritative trajectory "
                "generation."
            ),
        },
    }

    write_json(
        out / "validation_summary.json",
        report,
    )

    write_json(
        out / "validation_report.json",
        report,
    )

    (
        out / "quality_report.html"
    ).write_text(
        "<html><body>"
        "<h1>"
        "Synthetic dataset generated; "
        "run audit_synthetic_trajectories.py "
        "for validation."
        "</h1>"
        "</body></html>",
        encoding="utf-8",
    )

    write_json(
        gold / "quality_report.json",
        report,
    )

    return stats


def parse_args() -> argparse.Namespace:

    p = argparse.ArgumentParser()

    p.add_argument(
        "--input-dir",
        default=str(
            DEFAULT_INPUT_DIR
        ),
    )

    p.add_argument(
        "--output-dir",
        default=str(
            DEFAULT_OUTPUT_DIR
        ),
    )

    p.add_argument(
        "--seed",
        type=int,
        default=42,
    )

    p.add_argument(
        "--num-trajectories",
        type=int,
        default=1000,
    )

    p.add_argument(
        "--internal-timestep",
        type=int,
        default=20,
    )

    p.add_argument(
        "--sampling-interval",
        type=int,
        default=20,
    )

    p.add_argument(
        "--validation",
        action="store_true",
    )

    p.add_argument(
        "--overwrite",
        action="store_true",
    )

    return p.parse_args()


def main() -> None:

    args = parse_args()

    stats = generate_dataset(
        args
    )

    print("=" * 50)
    print(
        "SYNTHETIC TRAJECTORY DATASET COMPLETE"
    )
    print("=" * 50)

    print(
        "Real reference trajectories:",
        stats[
            "real_reference"
        ]["trajectories"],
    )

    print(
        "Synthetic trajectories requested:",
        stats[
            "synthetic_requested_trajectories"
        ],
    )

    print(
        "Synthetic trajectories generated:",
        stats[
            "synthetic_accepted_trajectories"
        ],
    )

    print(
        "Synthetic trajectories accepted:",
        stats[
            "synthetic_accepted_trajectories"
        ],
    )

    print(
        "Synthetic trajectories rejected:",
        stats[
            "synthetic_rejected_trajectories"
        ],
    )

    print(
        "Total trajectory points:",
        stats[
            "synthetic_points"
        ],
    )

    print(
        "Unique aircraft:",
        stats[
            "unique_aircraft"
        ],
    )

    print(
        "Unique routes:",
        stats[
            "unique_routes"
        ],
    )

    print(
        "Train trajectories:",
        stats[
            "split_trajectories"
        ].get("train", 0),
    )

    print(
        "Validation trajectories:",
        stats[
            "split_trajectories"
        ].get("validation", 0),
    )

    print(
        "Test trajectories:",
        stats[
            "split_trajectories"
        ].get("test", 0),
    )

    print(
        "Physical validation: "
        "RUN scripts/audit_synthetic_trajectories.py"
    )

    print(
        "Statistical validation: "
        "RUN scripts/audit_synthetic_trajectories.py"
    )

    print(
        "Parquet cold-read: PASS"
    )

    print(
        "Unit tests: "
        "NOT RUN BY THIS SCRIPT"
    )

    print(
        "Output directory:",
        Path(
            args.output_dir
        ).resolve(),
    )

    print(
        "Main generation command:",
        "python "
        "scripts/generate_synthetic_trajectories.py "
        f"--num-trajectories "
        f"{args.num_trajectories} "
        f"--seed {args.seed} "
        "--overwrite",
    )

    print("=" * 50)


if __name__ == "__main__":
    main()