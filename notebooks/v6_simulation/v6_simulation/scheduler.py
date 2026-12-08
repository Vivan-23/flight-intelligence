from datetime import datetime, timedelta, timezone
from typing import List
import math

from .config import AIRPORTS, ROUTES, EXPANSION_ROUTES
from .schemas import FlightInstance
from .route_capacity import serialize_schedule

AIRLINES = [
    ("AI","Air India","A320"),
    ("6E","IndiGo","A320"),
    ("UK","Vistara","A320"),
    ("IX","Air India Express","B737"),
    ("SG","SpiceJet","B737"),
]
WAVES = [(5,30),(7,15),(9,45),(12,0),(14,30),(17,0),(19,30),(21,30)]

def _duration_minutes(distance_km: float) -> int:
    cruise=760.0
    block = distance_km/cruise*60.0 + 35.0
    return max(55, int(round(block)))

# International services per directed route per day: regional routes (Gulf,
# South and South-East Asia) are busier than long-haul ones. These scale with
# traffic like domestic routes so the international share stays meaningful.
HUB_CAPACITY = 24.0  # Delhi / Mumbai hourly capacity: the busiest airports
INTERNATIONAL_REGIONAL_KM = 6000.0
INTERNATIONAL_REGIONAL_DAILY = 3
INTERNATIONAL_LONG_HAUL_DAILY = 1


def _daily_frequency(route, traffic_multiplier):
    domestic = AIRPORTS[route.origin].country == AIRPORTS[route.destination].country == "IN"
    if domestic:
        # Demand scales with both airports' size: trunk routes between hubs
        # stay busy, regional routes run a few times a day instead of as often.
        demand = math.sqrt(AIRPORTS[route.origin].capacity_per_hour *
                           AIRPORTS[route.destination].capacity_per_hour) / HUB_CAPACITY
        return max(1, round(route.min_daily * traffic_multiplier * min(1.0, demand)))
    if route.distance_km <= INTERNATIONAL_REGIONAL_KM:
        return INTERNATIONAL_REGIONAL_DAILY
    return INTERNATIONAL_LONG_HAUL_DAILY


def _pick_airline(route_index, day, wave):
    return AIRLINES[(route_index + day + wave) % len(AIRLINES)]

def build_expansion_schedule(start, *, days=7, prefix=""):
    """Add repeatable future services without renumbering the saved schedule.

    Each expansion route has one departure per UTC day. IDs depend only on
    date and route, so restarting can safely merge the schedule again.
    Departures are staggered over the day, and the live regulator enforces
    departure spacing when they become due.
    """
    import hashlib
    start = start.astimezone(timezone.utc)
    midnight = start.replace(hour=0, minute=0, second=0, microsecond=0)
    tick_phase = timedelta(seconds=start.second % 10, microseconds=start.microsecond)
    flights = []
    for day in range(days):
        day_start = midnight + timedelta(days=day)
        for route in EXPANSION_ROUTES:
            key = f"{day_start:%Y%m%d}-{route.route_id}"
            value = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big")
            departure = day_start + timedelta(minutes=value % 1440) + tick_phase
            if departure <= start:
                continue
            arrival = departure + timedelta(minutes=_duration_minutes(route.distance_km))
            code, _, model = AIRLINES[value % len(AIRLINES)]
            flight_id = f"{prefix + '-' if prefix else ''}XS-{key}"
            flights.append(FlightInstance(
                flight_id=flight_id, base_flight_id=flight_id, week=1,
                day_of_week=departure.isoweekday(), origin=route.origin,
                destination=route.destination, scheduled_departure=departure,
                scheduled_arrival=arrival, actual_departure=departure,
                actual_arrival=arrival, status="SCHEDULED", airline=code,
                flight_number=f"{code}{1000 + value % 9000}", aircraft_id="",
                aircraft_model=model, distance_km=route.distance_km,
                route_id=route.route_id))
    return flights

def _assign_aircraft(flights):
    # Deterministic greedy tail assignment with turnaround constraints.
    tails=[]
    last_end={}
    for f in sorted(flights, key=lambda x:x.actual_departure):
        chosen=None
        for tail in tails:
            if last_end[tail] <= f.actual_departure - timedelta(minutes=45):
                chosen=tail
                break
        if chosen is None:
            chosen=f"VT-V6-{len(tails)+1:03d}"
            tails.append(chosen)
        f.aircraft_id=chosen
        last_end[chosen]=f.actual_arrival
    return flights

def build_base_week(start_date="2026-09-07", traffic_multiplier=1) -> List[FlightInstance]:
    if not isinstance(traffic_multiplier, int) or not 1 <= traffic_multiplier <= 8:
        raise ValueError("traffic_multiplier must be an integer between 1 and 8")
    start=datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
    flights=[]
    seq=1
    for day in range(7):
        day_start=start+timedelta(days=day)
        for ri,route in enumerate(ROUTES):
            freq=_daily_frequency(route, traffic_multiplier)
            for occurrence in range(freq):
                wave=WAVES[(ri+day+occurrence)%len(WAVES)]
                dep=day_start.replace(hour=wave[0],minute=wave[1],second=0,microsecond=0)
                # Small deterministic wave staggering prevents mass simultaneous departures.
                dep += timedelta(minutes=(ri*7 + occurrence*17)%43)
                arr=dep+timedelta(minutes=_duration_minutes(route.distance_km))
                airline_iata,_,model=_pick_airline(ri,day,occurrence)
                num=1000+((ri*7+day*11+occurrence)%8000)
                fid=f"V6B-{day+1:02d}-{ri+1:03d}-{occurrence+1}"
                flights.append(FlightInstance(
                    flight_id=fid, base_flight_id=fid, week=1,
                    day_of_week=day, origin=route.origin, destination=route.destination,
                    scheduled_departure=dep, scheduled_arrival=arr,
                    actual_departure=dep, actual_arrival=arr, status="SCHEDULED",
                    airline=airline_iata, flight_number=f"{airline_iata}{num}",
                    aircraft_id="", aircraft_model=model, distance_km=route.distance_km,
                    route_id=route.route_id
                ))
                seq+=1
    flights,_=serialize_schedule(flights)
    return _assign_aircraft(flights)
