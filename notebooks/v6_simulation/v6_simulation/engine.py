"""
Recursive 5-second V6 realtime simulation engine.

Each active flight maintains a rolling V5 input history. Every engine step:

    current 30-row history
        ↓
       V5
        ↓
    next 5-second state
        ↓
    append to history
        ↓
    remove oldest row
        ↓
    repeat

The engine advances ALL active flights by exactly the same simulation
interval, producing one world snapshot per tick.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional

import math
import pandas as pd

from .schemas import FlightInstance


DEFAULT_STEP_SECONDS = 5
V5_HISTORY_ROWS = 30


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

V5Predictor = Callable[
    [pd.DataFrame, float, float],
    pd.DataFrame,
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _utc(value: Any) -> datetime:
    # Fast path: plain datetimes (the engine's own values) need no pandas.
    if type(value) is datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        if value.utcoffset() == timedelta(0):
            return value
        return value.astimezone(timezone.utc)
    ts = pd.Timestamp(value)

    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    else:
        ts = ts.tz_convert("UTC")

    return ts.to_pydatetime()


def _track_from_sincos(sin_value: float, cos_value: float) -> float:
    return float(
        (math.degrees(math.atan2(sin_value, cos_value)) + 360.0) % 360.0
    )


def _normalise_timestamp(value: Any) -> str:
    return (
        _utc(value)
        .astimezone(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


# ---------------------------------------------------------------------------
# Recursive flight state
# ---------------------------------------------------------------------------

@dataclass
class RecursiveFlightState:
    """
    State maintained for one aircraft.

    `history` is the rolling 30-row state window supplied to V5.

    The newest state in `history` is always the aircraft's latest
    recursively generated state.
    """

    flight: FlightInstance
    history: pd.DataFrame

    now: Optional[datetime] = None

    step_seconds: int = DEFAULT_STEP_SECONDS
    history_rows: int = V5_HISTORY_ROWS

    generated_points: List[Dict[str, Any]] = field(default_factory=list)
    # Rows appended by the batched fast path; merged into ``history`` lazily.
    pending_rows: List[Dict[str, Any]] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        if self.step_seconds <= 0:
            raise ValueError("step_seconds must be > 0")

        if self.history_rows <= 0:
            raise ValueError("history_rows must be > 0")

        self.history = self.history.copy()

        if "timestamp_utc" not in self.history.columns:
            raise ValueError(
                f"{self.flight.flight_id}: history must contain timestamp_utc"
            )

        if self.history.empty:
            raise ValueError(
                f"{self.flight.flight_id}: recursive history is empty"
            )

        self.history["timestamp_utc"] = pd.to_datetime(
            self.history["timestamp_utc"],
            utc=True,
        )

        self.history = (
            self.history
            .sort_values("timestamp_utc")
            .tail(self.history_rows)
            .reset_index(drop=True)
        )

        # The V5 history already contains the latest known state.
        # Recursion must therefore start from the LAST history timestamp,
        # not from the aircraft's departure timestamp.
        if self.now is None:
            self.now = self.history.iloc[-1]["timestamp_utc"]

        self.now = _utc(self.now)
        # Seed boundaries never change for a state object, so the world clock
        # can test them without touching the DataFrame every tick.
        self.seed_start = _utc(self.history.iloc[0]["timestamp_utc"])
        self.seed_end = _utc(self.history.iloc[-1]["timestamp_utc"])

    def materialize(self) -> pd.DataFrame:
        """Merge fast-path rows into ``history`` (keeps the newest rows).

        Called only when a DataFrame is actually needed (checkpoints), so the
        per-tick fast path never builds pandas objects.
        """
        if self.pending_rows:
            fresh = pd.DataFrame(self.pending_rows[-self.history_rows:])
            fresh["timestamp_utc"] = pd.to_datetime(fresh["timestamp_utc"], utc=True)
            frames = [fresh] if len(fresh) >= self.history_rows else [self.history, fresh]
            self.history = (
                pd.concat(frames, ignore_index=True)
                .tail(self.history_rows)
                .reset_index(drop=True)
            )
            self.pending_rows = []
        return self.history

    def advance_fast(self, output: Mapping[str, Any]) -> Dict[str, Any]:
        """Accept one predictor output for the next tick without pandas work."""
        target = self.now + timedelta(seconds=self.step_seconds)
        timestamp = _utc(output["timestamp_utc"])
        if timestamp != target:
            raise RuntimeError(
                f"{self.flight.flight_id}: predictor returned {timestamp}, expected {target}"
            )
        row = dict(output)
        row["timestamp_utc"] = timestamp
        row.setdefault("trajectory_id", self.flight.flight_id)
        row.setdefault("destination_icao", self.flight.destination)
        self.pending_rows.append(row)
        # Bound memory without touching pandas: only the newest rows matter.
        if len(self.pending_rows) > 2 * self.history_rows:
            del self.pending_rows[:-self.history_rows]
        self.now = timestamp
        return self._api_point(row)
    # ------------------------------------------------------------------
    # Current state
    # ------------------------------------------------------------------

    @property
    def current_row(self) -> pd.Series:
        if self.history.empty:
            raise RuntimeError(
                f"{self.flight.flight_id}: recursive history is empty"
            )

        return self.history.iloc[-1]

    # ------------------------------------------------------------------
    # Predictor output → next state
    # ------------------------------------------------------------------

    def _extract_next_state(
        self,
        trajectory: pd.DataFrame,
        target_time: datetime,
    ) -> Dict[str, Any]:
        """
        Extract the first predictor-generated state at or after target_time.
        """

        if trajectory is None or trajectory.empty:
            raise RuntimeError(
                f"{self.flight.flight_id}: predictor returned an empty trajectory"
            )

        df = trajectory.copy()

        if "timestamp_utc" not in df.columns:
            raise RuntimeError(
                f"{self.flight.flight_id}: predictor output has no timestamp_utc"
            )

        df["timestamp_utc"] = pd.to_datetime(
            df["timestamp_utc"],
            utc=True,
        )

        df = df.sort_values("timestamp_utc")
        target = pd.Timestamp(target_time)

        # Find the two V5 points surrounding the requested timestamp.
        before = df[df["timestamp_utc"] <= target]
        after = df[df["timestamp_utc"] >= target]

        # The predictor starts after the requested target.
        if before.empty:
            raise RuntimeError(
                f"{self.flight.flight_id}: predictor output starts at "
                f"{df['timestamp_utc'].iloc[0]}, but target is {target_time}"
            )

        # The predictor does not extend far enough into the future.
        if after.empty:
            raise RuntimeError(
                f"{self.flight.flight_id}: predictor output does not cover "
                f"target time {target_time}"
            )

        row_before = before.iloc[-1]
        row_after = after.iloc[0]

        # Exact timestamp already exists.
        if row_before["timestamp_utc"] == row_after["timestamp_utc"]:
            row = row_before.copy()

        # Otherwise interpolate between the two V5 points.
        else:
            t0 = row_before["timestamp_utc"]
            t1 = row_after["timestamp_utc"]

            ratio = (
                (target - t0).total_seconds()
                / (t1 - t0).total_seconds()
            )

            row = row_before.copy()

            for column in df.columns:
                if column == "timestamp_utc":
                    continue

                v0 = row_before[column]
                v1 = row_after[column]

                if (
                    pd.notna(v0)
                    and pd.notna(v1)
                    and isinstance(v0, (int, float))
                    and isinstance(v1, (int, float))
                ):
                    row[column] = v0 + ratio * (v1 - v0)

            row["timestamp_utc"] = target
        state: Dict[str, Any] = {}

        for column in df.columns:
            if column == "timestamp_utc":
                continue

            value = row[column]

            # Convert numpy/pandas scalars into normal Python values.
            if pd.isna(value):
                continue

            if hasattr(value, "item"):
                try:
                    value = value.item()
                except Exception:
                    pass

            state[column] = value

        state["timestamp_utc"] = _utc(row["timestamp_utc"])

        return state

    # ------------------------------------------------------------------
    # Recursive step
    # ------------------------------------------------------------------

    def step(
        self,
        predictor: V5Predictor,
    ) -> Dict[str, Any]:
        """
        Generate exactly one recursive state transition.

        Current rolling history
                    ↓
                   V5
                    ↓
              next state
                    ↓
              rolling history
        """

        target_time = self.now + timedelta(seconds=self.step_seconds)

        destination = self.flight.destination

        destination_lat = None
        destination_lon = None

        # Avoid coupling this engine to a specific airport schema.
        # The predictor callback may also use these values from its closure.
        from .config import AIRPORTS

        if destination in AIRPORTS:
            destination_airport = AIRPORTS[destination]
            destination_lat = destination_airport.lat
            destination_lon = destination_airport.lon

        if destination_lat is None or destination_lon is None:
            raise RuntimeError(
                f"{self.flight.flight_id}: destination {destination} "
                "is not present in AIRPORTS"
            )

        # --------------------------------------------------------------
        # THIS IS THE RECURSIVE V5 CALL
        # --------------------------------------------------------------

        predicted_trajectory = predictor(
            self.history.copy(),
            float(destination_lat),
            float(destination_lon),
        )

        # --------------------------------------------------------------
        # Extract exactly one future state
        # --------------------------------------------------------------

        next_state = self._extract_next_state(
            predicted_trajectory,
            target_time,
        )

        # --------------------------------------------------------------
        # Ensure the recursive state is timestamped at the simulation
        # state selected by V5.
        # --------------------------------------------------------------

        self.now = _utc(next_state["timestamp_utc"])

        # --------------------------------------------------------------
        # Append new state to rolling V5 history.
        # --------------------------------------------------------------

        next_row = dict(next_state)

        # V5 emits kinematic values only, so recursive output does not always
        # contain stable identity/context from the original seed. Preserve the
        # identifiers required by the next V5 callback; otherwise the second
        # recursive call sees ``trajectory_id = NaN`` and cannot find its
        # RealTimeFlightState.
        for column in ("trajectory_id", "destination_icao"):
            if column not in self.history.columns or column in next_row:
                continue
            values = self.history[column].dropna()
            if not values.empty:
                next_row[column] = values.iloc[-1]

        # Pandas accepts a dictionary containing the same feature columns.
        self.history = pd.concat(
            [
                self.history,
                pd.DataFrame([next_row]),
            ],
            ignore_index=True,
        )

        self.history["timestamp_utc"] = pd.to_datetime(
            self.history["timestamp_utc"],
            utc=True,
        )

        self.history = (
            self.history
            .sort_values("timestamp_utc")
            .tail(self.history_rows)
            .reset_index(drop=True)
        )

        point = self._api_point(next_state)

        self.generated_points.append(point)

        return point

    # ------------------------------------------------------------------
    # API-neutral snapshot point
    # ------------------------------------------------------------------

    def _api_point(self, row: Mapping[str, Any]) -> Dict[str, Any]:
        sin_value = row.get("track_sin")
        cos_value = row.get("track_cos")

        if sin_value is not None and cos_value is not None:
            track_deg = _track_from_sincos(
                float(sin_value),
                float(cos_value),
            )
        else:
            track_deg = float(row.get("track_deg", 0.0))

        return {
            "flight_id": self.flight.flight_id,
            "timestamp": _normalise_timestamp(row["timestamp_utc"]),
            "latitude": float(row["latitude"]),
            "longitude": float(row["longitude"]),
            "altitude_ft": float(row["altitude_ft"]),
            "ground_speed_kt": float(row["ground_speed_kt"]),
            "vertical_rate_fpm": float(
                row.get("vertical_rate_fpm", 0.0)
            ),
            "track_deg": track_deg,
            "acceleration_kt_per_sec": float(
                row.get("acceleration_kt_per_sec", 0.0)
            ),
            "turn_rate_deg_per_sec": float(
                row.get("turn_rate_deg_per_sec", 0.0)
            ),
            "phase": str(row.get("phase", "enroute")),
        }


# ---------------------------------------------------------------------------
# World engine
# ---------------------------------------------------------------------------

class RecursiveRealtimeEngine:
    """
    Advances all active flights recursively in 5-second simulation steps.

    One call to `step()`:

        Flight A → V5 → A(t+5)
        Flight B → V5 → B(t+5)
        Flight C → V5 → C(t+5)
        ...
                    ↓
              world snapshot
    """

    def __init__(
        self,
        flights: Iterable[FlightInstance],
        initial_histories: Mapping[str, pd.DataFrame],
        predictor: V5Predictor,
        *,
        start_time: Optional[datetime] = None,
        step_seconds: int = DEFAULT_STEP_SECONDS,
        history_rows: int = V5_HISTORY_ROWS,
    ) -> None:

        if step_seconds <= 0:
            raise ValueError("step_seconds must be > 0")

        self.step_seconds = step_seconds
        self.predictor = predictor

        flights_list = list(flights)

        self.flights: Dict[str, FlightInstance] = {
            flight.flight_id: flight
            for flight in flights_list
        }

        self.states: Dict[str, RecursiveFlightState] = {}

        for flight in flights_list:
            history = initial_histories.get(flight.flight_id)

            if history is None:
                raise ValueError(
                    f"No initial V5 history supplied for "
                    f"{flight.flight_id}"
                )

            initial_time = None

            self.states[flight.flight_id] = RecursiveFlightState(
                flight=flight,
                history=history,
                now=None,
                step_seconds=step_seconds,
                history_rows=history_rows,
            )

        self.tick_number = 0

    # ------------------------------------------------------------------
    # One global 5-second tick
    # ------------------------------------------------------------------

    def step(self) -> Dict[str, Any]:
        """
        Advance every flight by one simulation step.

        Returns ONE snapshot containing every flight.
        """

        self.tick_number += 1

        timestamp_before = self.timestamp

        flight_snapshots: List[Dict[str, Any]] = []

        for flight_id in self.flights:
            state = self.states[flight_id]

            # Cancelled flights do not enter V5 recursion.
            if state.flight.status == "CANCELLED":
                flight_snapshots.append(
                    {
                        "flight_id": flight_id,
                        "status": "CANCELLED",
                        "timestamp": _normalise_timestamp(
                            timestamp_before
                            + timedelta(seconds=self.step_seconds)
                        ),
                    }
                )
                continue

            point = state.step(self.predictor)

            flight_snapshots.append(
                {
                    "flight_id": flight_id,
                    "status": self._flight_status(state),
                    "timestamp": point["timestamp"],
                    "state": point,
                }
            )

        return {
            "tick": self.tick_number,
            "timestamp": _normalise_timestamp(self.timestamp),
            "step_seconds": self.step_seconds,
            "flight_count": len(flight_snapshots),
            "flights": flight_snapshots,
        }

    # ------------------------------------------------------------------
    # Current simulation time
    # ------------------------------------------------------------------

    @property
    def timestamp(self) -> datetime:
        if not self.states:
            return datetime.now(timezone.utc)

        return max(
            state.now
            for state in self.states.values()
        )

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    @staticmethod
    def _flight_status(state: RecursiveFlightState) -> str:
        if state.flight.status == "CANCELLED":
            return "CANCELLED"

        if state.now < _utc(state.flight.actual_departure):
            return "SCHEDULED"

        if state.now >= _utc(state.flight.actual_arrival):
            return "ARRIVED"

        return "AIRBORNE"

    # ------------------------------------------------------------------
    # Current state inspection
    # ------------------------------------------------------------------

    def snapshot(self) -> Dict[str, Any]:
        """
        Return the latest recursively generated state without
        advancing the simulation.
        """

        flights = []

        for flight_id, state in self.states.items():
            if state.generated_points:
                current = state.generated_points[-1]
            else:
                current_row = state.current_row

                current = state._api_point(current_row)

            flights.append(
                {
                    "flight_id": flight_id,
                    "status": self._flight_status(state),
                    "timestamp": current["timestamp"],
                    "state": current,
                }
            )

        return {
            "tick": self.tick_number,
            "timestamp": _normalise_timestamp(self.timestamp),
            "step_seconds": self.step_seconds,
            "flight_count": len(flights),
            "flights": flights,
        }
