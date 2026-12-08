"""Incrementally maintain a repeatable future timetable for a live run."""
from collections import deque
from datetime import datetime, timedelta, timezone

from .scheduler import (AIRLINES, WAVES, _daily_frequency, _duration_minutes,
                        build_expansion_schedule)
from .config import ROUTES
from .schemas import FlightInstance
from .route_capacity import reserve_departure


def rolling_base(start, cutoff, multiplier, prefix, days=7):
    now = start.astimezone(timezone.utc)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    phase = timedelta(seconds=now.second % 10, microseconds=now.microsecond)
    for day in range(days):
        date = midnight + timedelta(days=day)
        if date < cutoff:
            continue
        for index, route in enumerate(ROUTES):
            for occurrence in range(_daily_frequency(route, multiplier)):
                wave = WAVES[(index + date.toordinal() + occurrence) % len(WAVES)]
                departure = date.replace(hour=wave[0], minute=wave[1]) + timedelta(minutes=(index*7 + occurrence*17)%43) + phase
                if departure <= now:
                    continue
                arrival = departure + timedelta(minutes=_duration_minutes(route.distance_km))
                code, _, model = AIRLINES[(index + date.toordinal() + occurrence) % len(AIRLINES)]
                fid = f"{prefix + '-' if prefix else ''}RS-{date:%Y%m%d}-{route.route_id}-{occurrence+1}"
                yield FlightInstance(flight_id=fid, base_flight_id=fid, week=1,
                    day_of_week=departure.weekday(), origin=route.origin, destination=route.destination,
                    scheduled_departure=departure, scheduled_arrival=arrival,
                    actual_departure=departure, actual_arrival=arrival, status="SCHEDULED",
                    airline=code, flight_number=f"{code}{1000+(index*7+date.toordinal()*11+occurrence)%8000}",
                    aircraft_id="", aircraft_model=model, distance_km=route.distance_km, route_id=route.route_id)


class RollingSchedule:
    def __init__(self, agent, start_date, week, multiplier, prefix, batch_size=4):
        self.agent, self.multiplier, self.prefix = agent, multiplier, prefix
        self.cutoff = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc) + timedelta(days=7*week)
        self.batch_size = batch_size
        self.pending = deque()
        self.pending_ids = set()
        self.last_day = None

    def tick(self):
        engine = self.agent.engine
        now = engine.now.astimezone(timezone.utc)
        if self.last_day != now.date():
            candidates = list(rolling_base(now, self.cutoff, self.multiplier, self.prefix))
            candidates.extend(build_expansion_schedule(now, prefix=self.prefix))
            for flight in sorted(candidates, key=lambda f: f.actual_departure):
                if flight.flight_id not in engine.flights and flight.flight_id not in self.pending_ids:
                    self.pending.append(flight)
                    self.pending_ids.add(flight.flight_id)
            self.last_day = now.date()
            print(f"Rolling timetable: {len(self.pending)} future flights awaiting provisioning.", flush=True)
        for _ in range(min(self.batch_size, len(self.pending))):
            flight = self.pending[0]
            if flight.flight_id in engine.flights or flight.actual_departure <= now:
                self.pending.popleft(); self.pending_ids.discard(flight.flight_id)
                continue
            same_route = [existing for existing in engine.flights.values()
                          if existing.origin == flight.origin and existing.destination == flight.destination]
            flight = reserve_departure(flight, same_route, separation_minutes=60, max_airborne=None)
            self.pending[0] = flight
            # Prepare before provisioning; either operation can be retried safely.
            state, v5 = self.agent._seed(flight)
            self.agent.publisher.provision([flight])
            engine.flights[flight.flight_id] = flight
            engine.states[flight.flight_id] = state
            self.agent.predictor.states[flight.flight_id] = v5
            self.pending.popleft(); self.pending_ids.discard(flight.flight_id)
