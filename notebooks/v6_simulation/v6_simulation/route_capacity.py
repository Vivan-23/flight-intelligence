"""One airborne flight per directed route, across all airlines.

Intervals are [departure, arrival): a new flight can depart exactly when the
previous flight leaves the simulation. Flight duration and scheduled times stay
unchanged; route waiting is reflected in actual times and delay_minutes.
"""
from dataclasses import replace
from datetime import timedelta
import math


def reserve_departure(flight, booked, turnaround_minutes=45):
    start = flight.actual_departure
    duration = flight.actual_arrival - start
    conflicts = []
    for other in booked:
        if other.flight_id == flight.flight_id or other.status == "CANCELLED":
            continue
        same_route = (other.origin, other.destination) == (flight.origin, flight.destination)
        same_tail = bool(flight.aircraft_id) and flight.aircraft_id == other.aircraft_id
        if same_route or same_tail:
            padding = timedelta(minutes=turnaround_minutes if same_tail else 0)
            conflicts.append((other.actual_departure-padding, other.actual_arrival+padding))
    for begin, end in sorted(conflicts):
        if start < end and start + duration > begin:
            start = flight.actual_departure + timedelta(minutes=math.ceil((end-flight.actual_departure).total_seconds()/60))
    extra_minutes = math.ceil((start-flight.actual_departure).total_seconds()/60)
    shift = timedelta(minutes=extra_minutes)
    return replace(flight, actual_departure=flight.actual_departure+shift,
                   actual_arrival=flight.actual_arrival+shift,
                   delay_minutes=flight.delay_minutes+extra_minutes)


def serialize_schedule(flights, turnaround_minutes=45):
    booked = []
    replacements = {}
    events = []
    for flight in sorted(flights, key=lambda f:(f.actual_departure,f.flight_id)):
        updated = flight if flight.status == "CANCELLED" else reserve_departure(flight,booked,turnaround_minutes)
        replacements[flight.flight_id] = updated
        booked.append(updated)
        extra = updated.delay_minutes-flight.delay_minutes
        if extra:
            events.append({"type":"ROUTE_CAPACITY_DELAY","flight_id":flight.flight_id,
                           "origin":flight.origin,"destination":flight.destination,"minutes":extra})
    return [replacements[f.flight_id] for f in flights], events


def route_conflicts(flights):
    routes = {}
    conflicts = []
    for f in sorted(flights,key=lambda f:(f.actual_departure,f.flight_id)):
        if f.status == "CANCELLED": continue
        key = (f.origin,f.destination)
        previous = routes.get(key)
        if previous and f.actual_departure < previous.actual_arrival:
            conflicts.append(f"{f.origin}->{f.destination}: route overlap {previous.flight_id}->{f.flight_id}")
        if previous is None or f.actual_arrival > previous.actual_arrival:
            routes[key] = f
    return conflicts
