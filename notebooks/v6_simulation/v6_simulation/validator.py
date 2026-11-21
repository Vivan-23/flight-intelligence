from dataclasses import dataclass, field
from collections import Counter, defaultdict
from typing import List, Dict, Any

from .config import AIRPORTS, ROUTES, V6Config
from .schemas import FlightInstance
from .route_capacity import MAX_AIRBORNE, peak_airborne, route_conflicts

@dataclass
class ValidationReport:
    ok: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)

    def summary(self):
        status="PASS" if self.ok else "FAIL"
        return f"[{status}] flights={self.stats.get('flights',0)} errors={len(self.errors)} warnings={len(self.warnings)}"

def validate_schedule(flights: List[FlightInstance], week: int=None, config: V6Config=None) -> ValidationReport:
    config=config or V6Config()
    errors=[]; warnings=[]

    ids=[f.flight_id for f in flights]
    dup=[x for x,c in Counter(ids).items() if c>1]
    if dup: errors.append(f"Duplicate flight IDs: {dup[:10]}")

    valid_status={"SCHEDULED","EXTRA","CANCELLED"}
    for f in flights:
        if f.origin not in AIRPORTS or f.destination not in AIRPORTS:
            errors.append(f"{f.flight_id}: unknown airport")
        if f.origin==f.destination:
            errors.append(f"{f.flight_id}: origin equals destination")
        if f.route_id not in {r.route_id for r in ROUTES}:
            errors.append(f"{f.flight_id}: unknown route {f.route_id}")
        if f.scheduled_arrival <= f.scheduled_departure:
            errors.append(f"{f.flight_id}: invalid scheduled times")
        if f.status not in valid_status:
            errors.append(f"{f.flight_id}: invalid status {f.status}")
        if f.delay_minutes < 0:
            errors.append(f"{f.flight_id}: negative delay")
        if f.status!="CANCELLED":
            if f.actual_arrival <= f.actual_departure:
                errors.append(f"{f.flight_id}: invalid actual times")
            expected=f.scheduled_departure+__import__('datetime').timedelta(minutes=f.delay_minutes)
            if f.actual_departure != expected:
                errors.append(f"{f.flight_id}: actual departure != scheduled + delay")

    errors.extend(route_conflicts(flights))
    peak = peak_airborne(flights)
    if peak > MAX_AIRBORNE:
        errors.append(f"planned airborne peak {peak} exceeds network cap {MAX_AIRBORNE}")

    # Hourly airport load checks. Use a soft warning threshold so synthetic capacity
    # does not silently invalidate a scenario; hard failures are structural only.
    dep_counts=Counter((f.origin,f.actual_departure.replace(minute=0,second=0,microsecond=0)) for f in flights if f.status!="CANCELLED")
    arr_counts=Counter((f.destination,f.actual_arrival.replace(minute=0,second=0,microsecond=0)) for f in flights if f.status!="CANCELLED")
    for (airport,hour),count in dep_counts.items():
        cap=AIRPORTS[airport].capacity_per_hour
        if count > cap:
            warnings.append(f"{airport} {hour.isoformat()}: departures {count}>{cap}")
    for (airport,hour),count in arr_counts.items():
        cap=AIRPORTS[airport].capacity_per_hour
        if count > cap:
            warnings.append(f"{airport} {hour.isoformat()}: arrivals {count}>{cap}")

    aircraft=defaultdict(list)
    for f in flights:
        if f.status!="CANCELLED":
            aircraft[f.aircraft_id].append(f)
    for tail,items in aircraft.items():
        items.sort(key=lambda x:x.actual_departure)
        for a,b in zip(items,items[1:]):
            if a.actual_arrival + __import__('datetime').timedelta(minutes=config.min_turnaround_minutes) > b.actual_departure:
                errors.append(f"{tail}: turnaround conflict {a.flight_id}->{b.flight_id}")

    stats={
        "flights":len(flights),
        "active_flights":sum(f.status!="CANCELLED" for f in flights),
        "cancelled":sum(f.status=="CANCELLED" for f in flights),
        "extra":sum(f.extra_flight for f in flights),
        "delayed":sum(f.delay_minutes>0 and f.status!="CANCELLED" for f in flights),
        "avg_delay_min":round(sum(f.delay_minutes for f in flights if f.status!="CANCELLED")/max(1,sum(f.status!="CANCELLED" for f in flights)),2),
        "airports":len(AIRPORTS),
        "unique_aircraft":len({f.aircraft_id for f in flights if f.aircraft_id}),
        "peak_airborne":peak,
        "international":sum(AIRPORTS[f.origin].country!="IN" or AIRPORTS[f.destination].country!="IN" for f in flights if f.status!="CANCELLED"),
    }
    return ValidationReport(ok=not errors,errors=errors,warnings=warnings,stats=stats)
