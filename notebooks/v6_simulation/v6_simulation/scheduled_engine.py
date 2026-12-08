"""Schedule-aware world clock for V6 flights driven by a fixed-step V5 predictor."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Mapping, Optional

import pandas as pd

from .engine import RecursiveFlightState, V5Predictor, _normalise_timestamp, _utc
from .schemas import FlightInstance
from .route_capacity import route_conflicts
from .v5_realtime_adapter import FlightCompleted


DEFAULT_WALL_TICK_SECONDS = 1
DEFAULT_SIMULATION_STEP_SECONDS = 10


class ScheduledRealtimeEngine:
    """Advance one shared V6 clock and emit one state per airborne flight.

    Initial V5 seed rows are emitted at their own timestamps.  Once a seed
    window is exhausted, the supplied V5 predictor is called once for every
    subsequent 10-second simulation tick. A planned arrival is an estimate,
    not a licence to remove an aircraft from the world: after departure, a
    flight remains in the simulation until V5 confirms that it reached its
    destination.
    """

    def __init__(
        self,
        flights: Iterable[FlightInstance],
        initial_histories: Mapping[str, pd.DataFrame],
        predictor: V5Predictor,
        *,
        start_time: datetime,
        simulation_step_seconds: int = DEFAULT_SIMULATION_STEP_SECONDS,
    ) -> None:
        if simulation_step_seconds <= 0:
            raise ValueError("simulation_step_seconds must be > 0")

        self.simulation_step_seconds = simulation_step_seconds
        self.predictor = predictor
        self.now = _utc(start_time)
        self.tick_number = 0
        self.completed = set()
        self.flights = {flight.flight_id: flight for flight in flights}
        conflicts = route_conflicts(self.flights.values())
        if conflicts:
            raise ValueError("Invalid route capacity: " + conflicts[0])
        self.states: Dict[str, RecursiveFlightState] = {}

        for flight_id, flight in self.flights.items():
            history = initial_histories.get(flight_id)
            if history is None:
                raise ValueError(f"No V5 history supplied for {flight_id}")
            state = RecursiveFlightState(
                flight=flight,
                history=history,
                step_seconds=simulation_step_seconds,
            )
            expected_first = _utc(flight.actual_departure)
            if state.seed_start != expected_first:
                raise ValueError(
                    f"{flight_id}: seed must begin at actual_departure so its "
                    "observations agree with the V6 schedule"
                )
            self.states[flight_id] = state

    def step(self) -> Dict[str, Any]:
        """Advance the clock once and return only currently airborne flights."""
        self.tick_number += 1
        self.now += timedelta(seconds=self.simulation_step_seconds)
        observations: List[Dict[str, Any]] = []
        arrivals: List[Dict[str, Any]] = []
        # Flights past their seed are predicted together when the predictor
        # supports it (one batched model call per tick instead of one per flight).
        step_batch = getattr(self.predictor, "step_batch", None)
        batched: List[str] = []
        slots: List[Any] = []

        for flight_id, flight in self.flights.items():
            if flight.status == "CANCELLED" or flight_id in self.completed:
                continue
            departure = _utc(flight.actual_departure)
            if self.now < departure:
                continue

            state = self.states[flight_id]
            if self.now <= state.seed_end:
                seed_rows = state.history[
                    pd.to_datetime(state.history["timestamp_utc"], utc=True)
                    == pd.Timestamp(self.now)
                ]
                if seed_rows.empty:
                    raise RuntimeError(
                        f"{flight_id}: no seed observation for {self.now.isoformat()}"
                    )
                point = state._api_point(seed_rows.iloc[-1])
            else:
                # Fixed 10-second V5 stepping must stay aligned to this world
                # clock.  Falling behind means the predictor contract was broken.
                if state.now + timedelta(seconds=self.simulation_step_seconds) != self.now:
                    raise RuntimeError(
                        f"{flight_id}: V5 state is out of sync with world clock"
                    )
                if step_batch is not None:
                    batched.append(flight_id)
                    slots.append(flight_id)
                    continue
                try:
                    point = state.step(self.predictor)
                except FlightCompleted:
                    self.completed.add(flight_id)
                    # Arrival time is the last emitted observation: the state
                    # in which the destination-capture criteria were met.
                    arrivals.append({
                        "flight_id": flight_id,
                        "arrived_at": _normalise_timestamp(state.now),
                    })
                    continue

            slots.append(self._observation(flight, point))

        if batched:
            results = step_batch(batched)
            for flight_id in batched:
                output = results.get(flight_id)
                if output is None:
                    self.completed.add(flight_id)
                    arrivals.append({
                        "flight_id": flight_id,
                        "arrived_at": _normalise_timestamp(self.states[flight_id].now),
                    })
            done = {}
            for flight_id in batched:
                output = results.get(flight_id)
                if output is not None:
                    point = self.states[flight_id].advance_fast(output)
                    done[flight_id] = self._observation(self.flights[flight_id], point)
            slots = [done.get(s) if isinstance(s, str) else s for s in slots]

        observations = [s for s in slots if s is not None]
        return {
            "tick": self.tick_number,
            "timestamp": _normalise_timestamp(self.now),
            "step_seconds": self.simulation_step_seconds,
            "flight_count": len(observations),
            "flights": observations,
            "arrivals": arrivals,
        }

    def _observation(self, flight: FlightInstance, point: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "flight_id": flight.flight_id,
            # Preserve the live position while the model is still flying
            # beyond its timetable.  Consumers can surface this as a delay
            # without treating the aircraft as landed.
            "status": (
                "DELAYED"
                if self.now >= _utc(flight.actual_arrival)
                else "AIRBORNE"
            ),
            "timestamp": point["timestamp"],
            "state": point,
        }
