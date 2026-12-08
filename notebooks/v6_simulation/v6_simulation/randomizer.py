from dataclasses import replace
from datetime import timedelta
from typing import List, Tuple
import random
from collections import defaultdict

from .config import AIRPORTS, ROUTES, V6Config
from .schemas import FlightInstance

WEATHER = ["THUNDERSTORM","HEAVY_RAIN","FOG","HIGH_WIND","HEAT"]
OPS = ["AIRCRAFT_ROTATION","CREW_DELAY","ATC_FLOW_RESTRICTION","RUNWAY_MAINTENANCE","GROUND_HANDLING"]

def _weighted_delay(rng, max_minutes):
    # Most delays are small; rare delays are large.
    u=rng.random()
    if u < .65: return rng.randint(5,35)
    if u < .92: return rng.randint(36,90)
    if u < .99: return rng.randint(91,180)
    return rng.randint(181,max_minutes)

def _clone(f, week):
    # Scenario week N occupies its own calendar week: N-1 weeks after the
    # base week. Without this offset all seven weeks would share dates.
    shift = timedelta(days=7 * (week - 1))
    return replace(
        f, week=week, flight_id=f"V6-W{week:02d}-{f.base_flight_id}",
        scheduled_departure=f.scheduled_departure + shift,
        scheduled_arrival=f.scheduled_arrival + shift,
        actual_departure=f.actual_departure + shift,
        actual_arrival=f.actual_arrival + shift,
    )

def randomize_week(base_week: List[FlightInstance], week: int, seed: int, config: V6Config=None) -> Tuple[List[FlightInstance], List[dict]]:
    if week < 2:
        raise ValueError("randomize_week is for week >= 2")
    config=config or V6Config()
    rng=random.Random(seed)
    flights=[_clone(f,week) for f in base_week]
    events=[]
    by_day=defaultdict(list)
    by_airport_day=defaultdict(list)
    for f in flights:
        by_day[f.day_of_week].append(f)
        by_airport_day[(f.origin,f.day_of_week)].append(f)

    disaster=None
    if rng.random() < config.disaster_probability_per_week:
        region=rng.choice([
            ["VIDP","VILK","VEPT","VIJP","VIAR","VISR","VIBY","VEGY","VEDH","VEPU","VEBN","VIAL"],
            ["VABB","VAPO","VAAH","VABO","VAID","VAAU"],
            ["VOBL","VOHS","VOMM","VOCI","VOTV","VOCL","VOTR","VOGO"],
            ["VECC","VEBS","VEGT","VARP","VABI","VEAP","VERC","VEDO","VEJH","VEBD","VEIM","VEAT"],
        ])
        disaster=rng.choice(["CYCLONE","SEVERE_STORM","FLOODING"])
        events.append({"type":"NATURAL_DISASTER","name":disaster,"airports":region})
        for f in flights:
            if f.origin in region or f.destination in region:
                f.disruption=disaster
                f.natural_disaster=disaster
                f.weather_severity=max(f.weather_severity,0.8)
                if rng.random()<0.25:
                    f.status="CANCELLED"

    # Daily airport congestion.
    for (airport,day), airport_flights in by_airport_day.items():
        if rng.random() < config.congestion_probability_per_airport_day:
            sev=rng.uniform(0.35,0.95)
            events.append({"type":"CONGESTION","airport":airport,"day":day,"severity":round(sev,3)})
            affected=[f for f in airport_flights if f.status!="CANCELLED"]
            for f in affected:
                f.congestion_severity=max(f.congestion_severity,sev)
                if rng.random() < 0.75:
                    f.delay_minutes += int(10+35*sev)

    # Weather/operations are day-scoped events.
    for day in range(7):
        if rng.random() < config.weather_event_probability_per_day:
            weather=rng.choice(WEATHER); sev=rng.uniform(0.25,0.9)
            airport=rng.choice(list(AIRPORTS))
            events.append({"type":"WEATHER","name":weather,"airport":airport,"day":day,"severity":round(sev,3)})
            for f in by_day[day]:
                if f.origin==airport or f.destination==airport:
                    f.weather_severity=max(f.weather_severity,sev)
                    if f.status!="CANCELLED" and rng.random()<0.75:
                        f.delay_minutes += int(8+50*sev)
        if rng.random() < config.operational_event_probability_per_day:
            op=rng.choice(OPS); airport=rng.choice(list(AIRPORTS))
            sev=rng.uniform(0.2,0.8)
            events.append({"type":"OPERATIONAL","name":op,"airport":airport,"day":day,"severity":round(sev,3)})
            for f in by_day[day]:
                if f.origin==airport and f.status!="CANCELLED":
                    f.disruption=op
                    f.delay_minutes += int(10+45*sev)

    # Flight-level randomization. Base services remain unless cancelled.
    for f in flights:
        if f.status=="CANCELLED":
            f.actual_departure=f.scheduled_departure
            f.actual_arrival=f.scheduled_arrival
            continue
        if rng.random() < config.cancellation_probability:
            f.status="CANCELLED"
            events.append({"type":"CANCELLATION","flight_id":f.flight_id})
            continue
        if rng.random() < config.delay_probability:
            f.delay_minutes=max(f.delay_minutes,_weighted_delay(rng,config.max_delay_minutes))
        f.actual_departure=f.scheduled_departure+timedelta(minutes=f.delay_minutes)
        f.actual_arrival=f.scheduled_arrival+timedelta(minutes=f.delay_minutes)
            # Propagate delays through each aircraft's scheduled rotation.
    by_tail = defaultdict(list)

    for flight in flights:
        if flight.status != "CANCELLED":
            by_tail[flight.aircraft_id].append(flight)

    for tail, tail_flights in by_tail.items():
        # The tail's operational sequence is its scheduled sequence.
        tail_flights.sort(key=lambda flight: flight.scheduled_departure)

        previous = None

        for current in tail_flights:
            if previous is not None:
                earliest_departure = (
                    previous.actual_arrival
                    + timedelta(minutes=config.min_turnaround_minutes)
                )

                if current.actual_departure < earliest_departure:
                    recovery_delay = int(
                        (earliest_departure - current.actual_departure)
                        .total_seconds() // 60
                    )

                    current.delay_minutes += recovery_delay
                    current.actual_departure = (
                        current.scheduled_departure
                        + timedelta(minutes=current.delay_minutes)
                    )
                    current.actual_arrival = (
                        current.scheduled_arrival
                        + timedelta(minutes=current.delay_minutes)
                    )

                    events.append({
                        "type": "ROTATION_RECOVERY_DELAY",
                        "aircraft_id": tail,
                        "flight_id": current.flight_id,
                        "minutes": recovery_delay,
                    })

            previous = current
    # Add extra demand/charter/recovery flights. These are explicitly separate from base services.
    for day in range(7):
        if rng.random() >= config.extra_flight_probability:
            continue
        n=rng.randint(1,config.max_extra_flights_per_day)
        for j in range(n):
            route=rng.choice(ROUTES)
            dep=flights[0].scheduled_departure.replace(hour=0,minute=0,second=0,microsecond=0) + timedelta(days=day,hours=rng.randint(5,22),minutes=rng.randint(0,59))
            dur=max(55,int(route.distance_km/760*60+35))
            airline,_,model=rng.choice([
                ("6E","IndiGo","A320"),("AI","Air India","A320"),("IX","Air India Express","B737"),("SG","SpiceJet","B737")
            ])
            base_id=f"EXTRA-{week}-{day+1}-{j+1}"
            f=FlightInstance(
                flight_id=f"V6-W{week:02d}-{base_id}",base_flight_id=base_id,week=week,
                day_of_week=day,origin=route.origin,destination=route.destination,
                scheduled_departure=dep,scheduled_arrival=dep+timedelta(minutes=dur),
                actual_departure=dep,actual_arrival=dep+timedelta(minutes=dur),
                status="EXTRA",airline=airline,flight_number=f"{airline}{rng.randint(100,9999)}",
                aircraft_id=f"VT-V6-EX-{week:02d}-{day+1:02d}-{j+1:02d}",aircraft_model=model,
                distance_km=route.distance_km,route_id=route.route_id,extra_flight=True
            )
            flights.append(f)
            events.append({"type":"EXTRA_FLIGHT","flight_id":f.flight_id,"route_id":route.route_id})
    
    # A lightweight reroute signal: preserve origin/destination for trajectory reproducibility,
    # while exposing that a route-level disruption exists. V5 can later consume a path/reroute object.
    return flights, events
