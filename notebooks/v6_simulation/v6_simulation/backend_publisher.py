"""HTTP publisher for the V6 schedule and V5 realtime observations."""

from __future__ import annotations

import time
from typing import Any, Dict, Iterable

import requests

from .config import AIRPORTS
from .schemas import FlightInstance


AIRLINE_NAMES = {
    "AI": "Air India",
    "6E": "IndiGo",
    "UK": "Vistara",
    "IX": "Air India Express",
    "SG": "SpiceJet",
}


class BackendPublisher:
    """Provision selected V6 flights and publish their latest states to .NET."""

    def __init__(self, base_url: str, *, timeout_seconds: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()
        self.airport_ids: Dict[str, int] = {}
        self.airline_ids: Dict[str, int] = {}
        self.route_ids: Dict[tuple[str, str], int] = {}

    def wait_until_ready(self, attempts: int = 150, delay_seconds: float = 2.0) -> None:
        for attempt in range(1, attempts + 1):
            try:
                response = self.session.get(
                    f"{self.base_url}/health", timeout=self.timeout_seconds
                )
                if response.ok:
                    return
            except requests.RequestException:
                pass
            if attempt < attempts:
                time.sleep(delay_seconds)
        raise RuntimeError(f"Backend did not become ready at {self.base_url}")

    def provision(self, flights: Iterable[FlightInstance]) -> None:
        """Create reference data and flights once; safe to call after restart."""
        for flight in flights:
            origin_id = self._ensure_airport(flight.origin)
            destination_id = self._ensure_airport(flight.destination)
            airline_code = flight.airline.upper()
            airline_id = self._ensure_airline(airline_code)
            route_id = self._ensure_route(
                flight.origin, flight.destination, origin_id, destination_id,
                flight.distance_km,
            )
            self._ensure_flight(
                flight, airline_id, origin_id, destination_id, route_id
            )

    def catalogue_count(self, run_prefix: str) -> int:
        """Count this run's persisted flights without loading its full roster."""
        response = self.session.get(
            f"{self.base_url}/api/flights",
            params={"runPrefix": run_prefix, "page": 1, "pageSize": 1},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        return int(response.json()["totalCount"])

    def trim_observations_after(self, checkpoint_time: Any, run_prefix: str) -> Dict[str, Any]:
        """Discard this run's observations beyond the recovery checkpoint.

        The prefix is mandatory: other runs' telemetry must never be trimmed.
        """
        if not run_prefix:
            raise ValueError("run_prefix is required for recovery trimming")
        timestamp = checkpoint_time.isoformat() if hasattr(checkpoint_time, "isoformat") else str(checkpoint_time)
        response = self.session.post(
            f"{self.base_url}/api/flight-trajectory-points/recovery/trim-after",
            params={"at": timestamp, "runPrefix": run_prefix}, timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        return response.json()

    def mark_arrived(self, flight_id: str, arrived_at: Any) -> None:
        """Persist physical destination capture as the flight's ARRIVED status."""
        timestamp = arrived_at.isoformat() if hasattr(arrived_at, "isoformat") else str(arrived_at)
        response = self.session.post(
            f"{self.base_url}/api/flights/{flight_id}/arrival",
            json={"arrivedAtUtc": timestamp}, timeout=self.timeout_seconds,
        )
        response.raise_for_status()

    def publish_snapshot(self, snapshot: Dict[str, Any]) -> None:
        """Write the newest state for every currently airborne flight."""
        for observation in snapshot["flights"]:
            state = observation["state"]
            payload = {
                "flightId": observation["flight_id"],
                "timestampUtc": state["timestamp"],
                "latitude": state["latitude"],
                "longitude": state["longitude"],
                "altitudeFt": state["altitude_ft"],
                "groundSpeedKt": state["ground_speed_kt"],
                "verticalRateFpm": state["vertical_rate_fpm"],
                "trackDeg": state["track_deg"],
                "accelerationKtPerSec": state["acceleration_kt_per_sec"],
                "turnRateDegPerSec": state["turn_rate_deg_per_sec"],
                "phase": state["phase"],
            }
            self._post("/api/flight-states", payload)

    def _ensure_airport(self, icao: str) -> int:
        if icao in self.airport_ids:
            return self.airport_ids[icao]
        found = self._get_optional(f"/api/airports/by-icao/{icao}")
        if found is None:
            airport = AIRPORTS[icao]
            found = self._post("/api/airports", {
                "icaoCode": airport.icao,
                "name": airport.name,
                "country": airport.country,
                "latitude": airport.lat,
                "longitude": airport.lon,
                "timeZone": airport.timezone,
            })
        self.airport_ids[icao] = int(found["airportId"])
        return self.airport_ids[icao]

    def _ensure_airline(self, code: str) -> int:
        if code in self.airline_ids:
            return self.airline_ids[code]
        page = self._get("/api/airlines?page=1&pageSize=100")
        found = next(
            (item for item in page["items"] if item.get("iataCode") == code),
            None,
        )
        if found is None:
            found = self._post("/api/airlines", {
                "name": AIRLINE_NAMES.get(code, code),
                "iataCode": code,
                "country": "India",
            })
        self.airline_ids[code] = int(found["airlineId"])
        return self.airline_ids[code]

    def _ensure_route(self, origin: str, destination: str, origin_id: int, destination_id: int, distance_km: float) -> int:
        key = (origin, destination)
        if key in self.route_ids:
            return self.route_ids[key]
        found = self._get_optional(
            f"/api/routes/find?originAirportId={origin_id}&destinationAirportId={destination_id}"
        )
        if found is None:
            found = self._post("/api/routes", {
                "originAirportId": origin_id,
                "destinationAirportId": destination_id,
                "distanceKm": distance_km,
            })
        self.route_ids[key] = int(found["routeId"])
        return self.route_ids[key]

    def _ensure_flight(self, flight: FlightInstance, airline_id: int, origin_id: int, destination_id: int, route_id: int) -> None:
        if self._get_optional(f"/api/flights/{flight.flight_id}") is not None:
            return
        base_id = None
        if not flight.extra_flight and flight.base_flight_id != flight.flight_id:
            if self._get_optional(f"/api/flights/{flight.base_flight_id}") is not None:
                base_id = flight.base_flight_id
        self._post("/api/flights", {
            "flightId": flight.flight_id,
            "baseFlightId": base_id,
            "airlineId": airline_id,
            "flightNumber": flight.flight_number,
            "originAirportId": origin_id,
            "destinationAirportId": destination_id,
            "routeId": route_id,
            "scheduledDepartureUtc": flight.scheduled_departure.isoformat(),
            "scheduledArrivalUtc": flight.scheduled_arrival.isoformat(),
            "actualDepartureUtc": flight.actual_departure.isoformat(),
            "actualArrivalUtc": flight.actual_arrival.isoformat(),
            "status": flight.status,
            "delayMinutes": flight.delay_minutes,
            "isExtraFlight": flight.extra_flight,
            "isRerouted": flight.rerouted,
        })

    def _get_optional(self, path: str) -> Dict[str, Any] | None:
        response = self.session.get(f"{self.base_url}{path}", timeout=self.timeout_seconds)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()

    def _get(self, path: str) -> Dict[str, Any]:
        response = self.session.get(f"{self.base_url}{path}", timeout=self.timeout_seconds)
        response.raise_for_status()
        return response.json()

    def _post(self, path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        response = self.session.post(
            f"{self.base_url}{path}", json=payload, timeout=self.timeout_seconds
        )
        response.raise_for_status()
        return response.json()
