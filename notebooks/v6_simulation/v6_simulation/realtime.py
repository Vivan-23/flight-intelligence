"""Realtime flight state and frontend trajectory buffering.

The V5 generator produces a flight trajectory that can contain mixed time
steps (for example 60 s early in the flight and 5 s near arrival).  The
frontend should not have to understand those model-specific steps.

This module turns a V5 trajectory into a stable, timestamped 5-second stream
and maintains a small prediction buffer ahead of the rendered aircraft.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Mapping, Optional

import math

import pandas as pd

from .config import AIRPORTS
from .schemas import FlightInstance


DEFAULT_INTERVAL_SECONDS = 5
DEFAULT_HORIZON_SECONDS = 60

# Fields the browser needs for smooth movement and aircraft telemetry.
POINT_FIELDS = (
    "timestamp",
    "latitude",
    "longitude",
    "altitude_ft",
    "ground_speed_kt",
    "vertical_rate_fpm",
    "track_deg",
    "acceleration_kt_per_sec",
    "turn_rate_deg_per_sec",
    "phase",
)

_INTERPOLATED_NUMERIC = (
    "latitude",
    "longitude",
    "altitude_ft",
    "ground_speed_kt",
    "vertical_rate_fpm",
    "acceleration_kt_per_sec",
    "turn_rate_deg_per_sec",
)


def _utc(value: Any) -> datetime:
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    else:
        ts = ts.tz_convert("UTC")
    return ts.to_pydatetime()


def _track_deg(sin_value: float, cos_value: float) -> float:
    # Track convention used by V5 is represented by sin/cos, so atan2 gives
    # the same continuous heading representation without 359 -> 0 jumps.
    return float((math.degrees(math.atan2(sin_value, cos_value)) + 360.0) % 360.0)


def resample_trajectory(
    trajectory: pd.DataFrame,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
) -> List[Dict[str, Any]]:
    """Convert an arbitrary V5 trajectory into fixed-interval API points."""
    if interval_seconds <= 0:
        raise ValueError("interval_seconds must be > 0")
    if trajectory is None or trajectory.empty:
        return []
    if "timestamp_utc" not in trajectory.columns:
        raise ValueError("V5 trajectory must contain timestamp_utc")

    df = trajectory.copy()
    df["_timestamp"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    df = df.sort_values("_timestamp").drop_duplicates("_timestamp")
    if len(df) == 0:
        return []

    numeric = [c for c in _INTERPOLATED_NUMERIC if c in df.columns]
    indexed = df.set_index("_timestamp")

    start = indexed.index[0]
    end = indexed.index[-1]
    # Preserve the first/last model timestamps and use exactly interval-sized
    # points inside the range.  The live buffer will select the desired horizon.
    target = pd.date_range(start=start, end=end, freq=f"{interval_seconds}s", tz="UTC")
    if len(target) == 0 or target[-1] != end:
        target = target.append(pd.DatetimeIndex([end]))

    work = indexed[numeric].astype(float).reindex(indexed.index.union(target)).sort_index()
    work[numeric] = work[numeric].interpolate(method="time").ffill().bfill()

    # Phase is categorical: use the most recent model phase at/before target.
    phases = indexed["phase"] if "phase" in indexed.columns else pd.Series("enroute", index=indexed.index)
    phases = phases.reindex(indexed.index.union(target)).ffill().bfill()

    sin_series = indexed["track_sin"].astype(float) if "track_sin" in indexed.columns else None
    cos_series = indexed["track_cos"].astype(float) if "track_cos" in indexed.columns else None
    if sin_series is not None and cos_series is not None:
        heading = pd.concat([sin_series, cos_series], axis=1).reindex(indexed.index.union(target)).interpolate(method="time").ffill().bfill()
        track_values = [
            _track_deg(float(row.track_sin), float(row.track_cos))
            for row in heading.loc[target].itertuples()
        ]
    elif "track_deg" in indexed.columns:
        track_values = [float(x) % 360.0 for x in indexed["track_deg"].reindex(target).interpolate(method="time").ffill().bfill()]
    else:
        track_values = [0.0] * len(target)

    points: List[Dict[str, Any]] = []
    for i, ts in enumerate(target):
        row = work.loc[ts]
        point = {
            "timestamp": ts.to_pydatetime().isoformat().replace("+00:00", "Z"),
            "latitude": float(row["latitude"]),
            "longitude": float(row["longitude"]),
            "altitude_ft": float(row["altitude_ft"]),
            "ground_speed_kt": float(row["ground_speed_kt"]),
            "vertical_rate_fpm": float(row["vertical_rate_fpm"]),
            "track_deg": float(track_values[i]),
            "acceleration_kt_per_sec": float(row["acceleration_kt_per_sec"]),
            "turn_rate_deg_per_sec": float(row["turn_rate_deg_per_sec"]),
            "phase": str(phases.loc[ts]),
        }
        points.append(point)
    return points


def _airport_point(icao: str, timestamp: datetime, phase: str) -> Dict[str, Any]:
    airport = AIRPORTS[icao]
    return {
        "timestamp": timestamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "latitude": airport.lat,
        "longitude": airport.lon,
        "altitude_ft": 0.0,
        "ground_speed_kt": 0.0,
        "vertical_rate_fpm": 0.0,
        "track_deg": 0.0,
        "acceleration_kt_per_sec": 0.0,
        "turn_rate_deg_per_sec": 0.0,
        "phase": phase,
    }


@dataclass
class RealtimeFlight:
    """A single flight with a current state and future prediction buffer."""

    flight: FlightInstance
    trajectory_points: List[Dict[str, Any]]
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS
    horizon_seconds: int = DEFAULT_HORIZON_SECONDS
    now: Optional[datetime] = None

    def __post_init__(self) -> None:
        if self.interval_seconds <= 0:
            raise ValueError("interval_seconds must be > 0")
        if self.horizon_seconds < self.interval_seconds:
            raise ValueError("horizon_seconds must be >= interval_seconds")
        self.trajectory_points.sort(key=lambda p: _utc(p["timestamp"]))
        if self.now is None:
            self.now = self.flight.actual_departure
        self.now = _utc(self.now)

    @property
    def _trajectory_start(self) -> datetime:
        if self.trajectory_points:
            return _utc(self.trajectory_points[0]["timestamp"])
        return self.flight.actual_departure

    @property
    def _trajectory_end(self) -> datetime:
        if self.trajectory_points:
            return _utc(self.trajectory_points[-1]["timestamp"])
        return self.flight.actual_arrival

    def _current_index(self) -> int:
        if not self.trajectory_points:
            return -1
        current = self.now
        index = -1
        for i, point in enumerate(self.trajectory_points):
            if _utc(point["timestamp"]) <= current:
                index = i
            else:
                break
        return index

    def _current_point(self) -> Dict[str, Any]:
        if self.flight.status == "CANCELLED":
            return _airport_point(self.flight.origin, self.now, "cancelled")
        if self.now < self._trajectory_start:
            return _airport_point(self.flight.origin, self.now, "scheduled")
        if not self.trajectory_points:
            return _airport_point(self.flight.destination, self.now, "arrival")
        idx = self._current_index()
        if idx < 0:
            return self.trajectory_points[0]
        if self.now >= self._trajectory_end:
            return self.trajectory_points[-1]
        return self.trajectory_points[idx]

    def _status(self) -> str:
        if self.flight.status == "CANCELLED":
            return "CANCELLED"
        if self.now < self._trajectory_start:
            return "SCHEDULED"
        if self.now >= self._trajectory_end:
            return "ARRIVED"
        return "AIRBORNE"

    def snapshot(self) -> Dict[str, Any]:
        """Return the stable JSON contract consumed by the frontend."""
        current = self._current_point()
        cutoff = self.now + timedelta(seconds=self.horizon_seconds)
        prediction = [
            p for p in self.trajectory_points
            if self.now < _utc(p["timestamp"]) <= cutoff
        ]

        # Keep the frontend supplied with a complete horizon where possible.
        # No fake points are generated beyond the V5 trajectory end.
        return {
            "flight_id": self.flight.flight_id,
            "base_flight_id": self.flight.base_flight_id,
            "status": self._status(),
            "origin": self.flight.origin,
            "destination": self.flight.destination,
            "airline": self.flight.airline,
            "flight_number": self.flight.flight_number,
            "aircraft_id": self.flight.aircraft_id,
            "aircraft_model": self.flight.aircraft_model,
            "scheduled_departure": self.flight.scheduled_departure.isoformat(),
            "scheduled_arrival": self.flight.scheduled_arrival.isoformat(),
            "actual_departure": self.flight.actual_departure.isoformat(),
            "actual_arrival": self.flight.actual_arrival.isoformat(),
            "delay_minutes": self.flight.delay_minutes,
            "weather_severity": self.flight.weather_severity,
            "congestion_severity": self.flight.congestion_severity,
            "disruption": self.flight.disruption,
            "natural_disaster": self.flight.natural_disaster,
            "rerouted": self.flight.rerouted,
            "extra_flight": self.flight.extra_flight,
            "timestamp": current["timestamp"],
            "current": current,
            "prediction": {
                "interval_seconds": self.interval_seconds,
                "horizon_seconds": self.horizon_seconds,
                "points": prediction,
            },
        }

    def advance(self, seconds: int = DEFAULT_INTERVAL_SECONDS) -> Dict[str, Any]:
        if seconds <= 0:
            raise ValueError("seconds must be > 0")
        self.now = self.now + timedelta(seconds=seconds)
        return self.snapshot()


class RealtimeWorld:
    """In-memory realtime view over V6 flight instances and V5 trajectories."""

    def __init__(
        self,
        flights: Iterable[FlightInstance],
        trajectories: Optional[Mapping[str, pd.DataFrame]] = None,
        *,
        now: Optional[datetime] = None,
        interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
        horizon_seconds: int = DEFAULT_HORIZON_SECONDS,
    ) -> None:
        self.interval_seconds = interval_seconds
        self.horizon_seconds = horizon_seconds
        self.flights = {f.flight_id: f for f in flights}
        trajectories = trajectories or {}
        self._states: Dict[str, RealtimeFlight] = {}
        for flight in self.flights.values():
            raw = trajectories.get(flight.flight_id)
            points = resample_trajectory(raw, interval_seconds) if raw is not None else []
            self._states[flight.flight_id] = RealtimeFlight(
                flight=flight,
                trajectory_points=points,
                interval_seconds=interval_seconds,
                horizon_seconds=horizon_seconds,
                now=now or flight.actual_departure,
            )

    def get_flight(self, flight_id: str) -> Optional[Dict[str, Any]]:
        state = self._states.get(flight_id)
        return state.snapshot() if state else None

    def list_flights(self) -> List[Dict[str, Any]]:
        return [self._states[fid].snapshot() for fid in self.flights]

    def tick(self, seconds: int = DEFAULT_INTERVAL_SECONDS) -> List[Dict[str, Any]]:
        return [state.advance(seconds) for state in self._states.values()]
