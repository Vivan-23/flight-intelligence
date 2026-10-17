from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional, Dict, Any

@dataclass
class FlightInstance:
    flight_id: str
    base_flight_id: str
    week: int
    day_of_week: int
    origin: str
    destination: str
    scheduled_departure: datetime
    scheduled_arrival: datetime
    actual_departure: datetime
    actual_arrival: datetime
    status: str
    airline: str
    flight_number: str
    aircraft_id: str
    aircraft_model: str
    distance_km: float
    route_id: str
    delay_minutes: int = 0
    weather_severity: float = 0.0
    congestion_severity: float = 0.0
    disruption: Optional[str] = None
    natural_disaster: Optional[str] = None
    rerouted: bool = False
    extra_flight: bool = False

    def to_dict(self) -> Dict[str, Any]:
        d=asdict(self)
        for k in ("scheduled_departure","scheduled_arrival","actual_departure","actual_arrival"):
            d[k]=d[k].isoformat()
        return d
