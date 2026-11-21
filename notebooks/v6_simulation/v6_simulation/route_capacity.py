"""Schedule capacity rules applied as ground delays.

* Directed route: departures on the same origin -> destination pair are at
  least ``ROUTE_SEPARATION_MINUTES`` apart (several aircraft may be airborne on
  one route, like real traffic in trail).
* Aircraft (tail): one flight at a time, with turnaround padding.
* Network: at most ``MAX_AIRBORNE`` flights planned to be airborne at once.
  A flight that would exceed it waits on the ground, like an ATC ground-delay
  programme.

Flight duration and scheduled times stay unchanged; waiting shows up in actual
times and delay_minutes.
"""
from bisect import bisect_left, insort
from dataclasses import replace
from datetime import timedelta
import math

import numpy as np

ROUTE_SEPARATION_MINUTES = 10
MAX_AIRBORNE = 200


def _minutes(delta):
    return math.ceil(delta.total_seconds() / 60)


class Reservations:
    """Incremental capacity book used to place flights one at a time."""

    def __init__(self, *, turnaround_minutes=45, separation_minutes=ROUTE_SEPARATION_MINUTES,
                 max_airborne=MAX_AIRBORNE):
        self.turnaround = timedelta(minutes=turnaround_minutes)
        self.separation = timedelta(minutes=separation_minutes)
        self.max_airborne = max_airborne
        self.route_departures = {}
        self.tail_intervals = {}
        self.epoch = None
        self.occupancy = np.zeros(0, dtype=np.int32)

    # -- occupancy (minute resolution) ---------------------------------
    def _span(self, start, end):
        if self.epoch is None:
            self.epoch = start - timedelta(days=1)
        a = _minutes(start - self.epoch)
        b = max(a + 1, _minutes(end - self.epoch))
        if a < 0:
            raise ValueError("flight departs before the reservation epoch")
        if b > len(self.occupancy):
            grown = np.zeros(max(b, 2 * len(self.occupancy)) + 1440, dtype=np.int32)
            grown[:len(self.occupancy)] = self.occupancy
            self.occupancy = grown
        return a, b

    def _first_full_minute(self, start, end):
        if self.max_airborne is None:
            return None
        a, b = self._span(start, end)
        full = np.flatnonzero(self.occupancy[a:b] >= self.max_airborne)
        return None if full.size == 0 else a + int(full[0])

    # -- placement ------------------------------------------------------
    def place(self, flight):
        """Return the earliest legal start for this flight (not yet booked)."""
        start = flight.actual_departure
        duration = flight.actual_arrival - flight.actual_departure
        key = (flight.origin, flight.destination)
        for _ in range(100000):
            moved = False
            # Route spacing against neighbouring departures.
            departures = self.route_departures.get(key, [])
            i = bisect_left(departures, start)
            for neighbour in departures[max(0, i - 1):i + 1]:
                if abs(start - neighbour) < self.separation:
                    start = neighbour + self.separation
                    moved = True
                    break
            # Same aircraft: no overlap, plus turnaround on both sides.
            if not moved and flight.aircraft_id:
                for begin, end in self.tail_intervals.get(flight.aircraft_id, []):
                    if start < end + self.turnaround and start + duration > begin - self.turnaround:
                        start = end + self.turnaround
                        moved = True
                        break
            # Network airborne cap.
            if not moved:
                full = self._first_full_minute(start, start + duration)
                if full is not None:
                    start = self.epoch + timedelta(minutes=full + 1)
                    moved = True
            if not moved:
                return start
        raise RuntimeError(f"No capacity found for {flight.flight_id}")

    def book(self, flight):
        key = (flight.origin, flight.destination)
        insort(self.route_departures.setdefault(key, []), flight.actual_departure)
        if flight.aircraft_id:
            self.tail_intervals.setdefault(flight.aircraft_id, []).append(
                (flight.actual_departure, flight.actual_arrival))
        if self.max_airborne is not None:
            a, b = self._span(flight.actual_departure, flight.actual_arrival)
            self.occupancy[a:b] += 1

    def reserve(self, flight):
        start = self.place(flight)
        extra = _minutes(start - flight.actual_departure)
        shift = timedelta(minutes=extra)
        updated = replace(flight, actual_departure=flight.actual_departure + shift,
                          actual_arrival=flight.actual_arrival + shift,
                          delay_minutes=flight.delay_minutes + extra)
        self.book(updated)
        return updated


def reserve_departure(flight, booked, turnaround_minutes=45, *,
                      separation_minutes=ROUTE_SEPARATION_MINUTES, max_airborne=MAX_AIRBORNE):
    """Place one flight against already-booked flights (used for live additions)."""
    book = Reservations(turnaround_minutes=turnaround_minutes,
                        separation_minutes=separation_minutes, max_airborne=max_airborne)
    others = [f for f in booked if f.flight_id != flight.flight_id and f.status != "CANCELLED"]
    if others:
        book.epoch = min(min(f.actual_departure for f in others), flight.actual_departure) - timedelta(days=1)
    for other in sorted(others, key=lambda f: f.actual_departure):
        book.book(other)
    return book.reserve(flight)


def serialize_schedule(flights, turnaround_minutes=45, *,
                       separation_minutes=ROUTE_SEPARATION_MINUTES, max_airborne=MAX_AIRBORNE):
    book = Reservations(turnaround_minutes=turnaround_minutes,
                        separation_minutes=separation_minutes, max_airborne=max_airborne)
    replacements = {}
    events = []
    for flight in sorted(flights, key=lambda f: (f.actual_departure, f.flight_id)):
        updated = flight if flight.status == "CANCELLED" else book.reserve(flight)
        replacements[flight.flight_id] = updated
        extra = updated.delay_minutes - flight.delay_minutes
        if extra:
            events.append({"type": "CAPACITY_DELAY", "flight_id": flight.flight_id,
                           "origin": flight.origin, "destination": flight.destination,
                           "minutes": extra})
    return [replacements[f.flight_id] for f in flights], events


def route_conflicts(flights, separation_minutes=ROUTE_SEPARATION_MINUTES):
    """Departures closer than the route separation on the same directed route."""
    separation = timedelta(minutes=separation_minutes)
    last = {}
    conflicts = []
    for f in sorted(flights, key=lambda f: (f.actual_departure, f.flight_id)):
        if f.status == "CANCELLED":
            continue
        key = (f.origin, f.destination)
        previous = last.get(key)
        if previous and f.actual_departure - previous.actual_departure < separation:
            conflicts.append(
                f"{f.origin}->{f.destination}: departures {previous.flight_id} and "
                f"{f.flight_id} closer than {separation_minutes} min")
        last[key] = f
    return conflicts


def peak_airborne(flights):
    """Largest number of flights planned to be airborne at the same time."""
    events = []
    for f in flights:
        if f.status == "CANCELLED":
            continue
        events.append((f.actual_departure, 1))
        events.append((f.actual_arrival, -1))
    current = peak = 0
    for _, change in sorted(events, key=lambda e: (e[0], e[1])):
        current += change
        peak = max(peak, current)
    return peak
