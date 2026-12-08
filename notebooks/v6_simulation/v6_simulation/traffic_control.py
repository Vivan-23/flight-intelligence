"""Keep the number of airborne aircraft inside a user-chosen range.

Runs once per world tick, before the engine advances:

* above the maximum: flights due to depart this tick beyond the allowance are
  held on the ground (a short ground delay, like an ATC ground-stop);
* below the minimum: extra India-related flights are added, departing a few
  minutes later, at a bounded rate so traffic ramps up smoothly.

Aircraft already airborne are never touched.
"""
from __future__ import annotations

import random
from dataclasses import replace
from datetime import timedelta

from .config import AIRPORTS, TRAFFIC_ROUTES, _haversine
from .engine import _utc
from .scheduler import AIRLINES, _duration_minutes
from .schemas import FlightInstance

HOLD_MINUTES = 5
# One runway's worth of departures: aircraft leaving the same airport are at
# least this far apart, whatever their destination, so they never climb out
# side by side.
AIRPORT_DEPARTURE_SPACING_MINUTES = 2
SPAWN_PER_TICK = 4
# Spawned flights depart 2-8 minutes ahead, so traffic is projected over that
# window: departures add aircraft, planned arrivals remove them.
LOOKAHEAD_MINUTES = 8
MAX_TARGET = 900
# Applied to new and not-yet-departed flights without changing the existing
# schedule signature stored in durable checkpoints.
LIVE_ROUTE_SEPARATION_MINUTES = 60


def validate_range(payload):
    """Return (min, max) or None (regulation off); raise ValueError if invalid."""
    if payload.get("enabled") is False:
        return None
    low, high = payload.get("min"), payload.get("max")
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (low, high)):
        raise ValueError("Airborne range needs whole numbers for min and max.")
    if not (0 <= low <= high <= MAX_TARGET) or high < 1:
        raise ValueError(f"Airborne range must satisfy 0 <= min <= max <= {MAX_TARGET}.")
    return low, high


class TrafficRegulator:
    def __init__(self, agent, *, rng_seed=7):
        self.agent = agent
        self.range = None
        self.airborne = 0
        self._rng_seed = rng_seed

    # -- bookkeeping -----------------------------------------------------
    def _scan(self, now, next_tick):
        engine = self.agent.engine
        airborne, due, upcoming, landing = 0, [], 0, 0
        horizon = now + timedelta(minutes=LOOKAHEAD_MINUTES)
        route_departures = {}
        for flight in engine.flights.values():
            if flight.status == "CANCELLED":
                continue
            departure = _utc(flight.actual_departure)
            route_departures.setdefault((flight.origin, flight.destination), []).append(departure)
            route_departures.setdefault(flight.origin, []).append(departure)
            if flight.flight_id in engine.completed:
                continue
            if departure <= now:
                airborne += 1
                if _utc(flight.actual_arrival) <= horizon:
                    landing += 1
            elif departure <= next_tick:
                due.append(flight)
            elif departure <= horizon:
                upcoming += 1
        return airborne, due, upcoming, landing, route_departures

    @staticmethod
    def _clear(departures, key, departure, ignore=None):
        """Route spacing on (origin, destination) and runway spacing at origin.

        `departures` holds both: tuple keys are routes, string keys airports.
        """
        checks = (
            (key, timedelta(minutes=LIVE_ROUTE_SEPARATION_MINUTES)),
            (key[0], timedelta(minutes=AIRPORT_DEPARTURE_SPACING_MINUTES)),
        )
        return all(
            abs(other - departure) >= spacing
            for bucket, spacing in checks
            for other in departures.get(bucket, []) if other != ignore
        )

    @staticmethod
    def _book(departures, key, departure):
        departures.setdefault(key, []).append(departure)
        departures.setdefault(key[0], []).append(departure)

    # -- per tick ----------------------------------------------------------
    def regulate(self):
        engine = self.agent.engine
        now = _utc(engine.now)
        next_tick = now + timedelta(seconds=engine.simulation_step_seconds)
        airborne, due, upcoming, landing, routes = self._scan(now, next_tick)
        self.airborne = airborne
        # Recheck departures at the gate even if traffic regulation is off.
        # Existing flights stay airborne; only not-yet-departed ones are held.
        conflicting = []
        seen_due = set()
        spacing = timedelta(minutes=LIVE_ROUTE_SEPARATION_MINUTES)
        for flight in sorted(due, key=lambda f: (f.actual_departure, f.flight_id)):
            key = (flight.origin, flight.destination)
            departure = _utc(flight.actual_departure)
            previous = any(t < departure and departure - t < spacing for t in routes.get(key, []))
            duplicate = (key, departure) in seen_due
            if previous or duplicate:
                conflicting.append(flight)
            seen_due.add((key, departure))
        if conflicting:
            self._hold(conflicting, routes)
            airborne, due, upcoming, landing, routes = self._scan(now, next_tick)
            self.airborne = airborne
        if self.range is None:
            return
        low, high = self.range
        allowance = max(0, high - airborne)
        if len(due) > allowance:
            self._hold(sorted(due, key=lambda f: (f.actual_departure, f.flight_id))[allowance:], routes)
        else:
            # Aim a little inside the range so traffic settles there, not on the edge.
            goal = min(high, low + max(2, (high - low) // 4))
            projected = airborne + len(due) + upcoming - landing
            if airborne < goal and projected < goal:
                self._spawn(min(SPAWN_PER_TICK, goal - projected), now, routes)

    def _hold(self, flights, routes):
        prepared, changes = [], []
        for old in flights:
            key = (old.origin, old.destination)
            start = _utc(old.actual_departure)
            departure = start + timedelta(minutes=HOLD_MINUTES)
            while not self._clear(routes, key, departure, ignore=start):
                departure += timedelta(minutes=1)
            shift = departure - start
            minutes = int(shift.total_seconds() // 60)
            updated = replace(old, actual_departure=old.actual_departure + shift,
                              actual_arrival=old.actual_arrival + shift,
                              delay_minutes=old.delay_minutes + minutes)
            self._book(routes, key, departure)
            state, v5 = self.agent._seed(updated)
            prepared.append((updated, state, v5))
            changes.append({"flightId": updated.flight_id, "status": updated.status,
                            "departure": updated.actual_departure.isoformat(),
                            "arrival": updated.actual_arrival.isoformat(),
                            "delayMinutes": updated.delay_minutes})
        try:
            self.agent._post("/api/simulation-control/worker/flight-times",
                             {"runId": str(self.agent.run_id), "changes": changes})
        except Exception as exc:  # holding is best-effort; never stall the clock
            print(f"Traffic hold not persisted ({exc}); flights depart on time", flush=True)
            return
        for flight, state, v5 in prepared:
            self.agent.engine.flights[flight.flight_id] = flight
            self.agent.engine.states[flight.flight_id] = state
            self.agent.predictor.states[flight.flight_id] = v5

    def _spawn(self, count, now, routes):
        engine = self.agent.engine
        rng = random.Random(self._rng_seed * 1_000_003 + engine.tick_number)
        prefix = self.agent.flight_prefix + "-" if self.agent.flight_prefix else ""
        added = 0
        for attempt in range(count * 10):
            if added >= count:
                break
            route = rng.choice(TRAFFIC_ROUTES)
            departure = now + timedelta(minutes=rng.randint(2, 8))
            key = (route.origin, route.destination)
            if not self._clear(routes, key, departure):
                continue
            fid = f"{prefix}TRF-{engine.tick_number}-{added + 1}"
            if fid in engine.flights:
                continue
            code, _name, model = rng.choice(AIRLINES)
            distance = _haversine(AIRPORTS[route.origin], AIRPORTS[route.destination])
            arrival = departure + timedelta(minutes=_duration_minutes(distance))
            flight = FlightInstance(
                flight_id=fid, base_flight_id=fid, week=1, day_of_week=departure.weekday(),
                origin=route.origin, destination=route.destination,
                scheduled_departure=departure, scheduled_arrival=arrival,
                actual_departure=departure, actual_arrival=arrival, status="EXTRA",
                airline=code, flight_number=f"{code}{rng.randint(1000, 9999)}",
                aircraft_id="", aircraft_model=model, distance_km=round(distance, 1),
                route_id=route.route_id, extra_flight=True)
            state, v5 = self.agent._seed(flight)
            try:
                self.agent.publisher.provision([flight])
            except Exception as exc:
                print(f"Traffic flight not provisioned ({exc})", flush=True)
                return
            engine.flights[fid] = flight
            engine.states[fid] = state
            self.agent.predictor.states[fid] = v5
            self._book(routes, key, departure)
            added += 1
