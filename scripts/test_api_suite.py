import json
import urllib.request
import urllib.error
import sys

BASE_URL = "http://localhost:5157"

test_results = []

def run_test(name, method, path, expected_status, payload=None):
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(url, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req.data = data
        
    actual_status = None
    response_body = None
    
    try:
        with urllib.request.urlopen(req) as resp:
            actual_status = resp.status
            raw = resp.read()
            if raw:
                try:
                    response_body = json.loads(raw.decode("utf-8"))
                except Exception:
                    response_body = raw.decode("utf-8")
    except urllib.error.HTTPError as e:
        actual_status = e.code
        raw = e.read()
        if raw:
            try:
                response_body = json.loads(raw.decode("utf-8"))
            except Exception:
                response_body = raw.decode("utf-8")
    except Exception as ex:
        actual_status = f"ERR: {ex}"
        
    passed = actual_status == expected_status
    test_results.append({
        "name": name,
        "method": method,
        "path": path,
        "expected": expected_status,
        "actual": actual_status,
        "passed": passed,
        "response": response_body
    })
    
    status_symbol = "PASS" if passed else "FAIL"
    print(f"[{status_symbol}] ({actual_status} expected {expected_status}) {method} {path} - {name}")
    return response_body

def main():
    print("=" * 80)
    print("Flight Intelligence Backend - Automated API Test Suite")
    print(f"Target Server: {BASE_URL}")
    print("=" * 80)
    
    # -------------------------------------------------------------
    # 1. Airports
    # -------------------------------------------------------------
    print("\n--- 1. Airports API ---")
    airports = run_test("GetAll Airports", "GET", "/api/airports", 200)
    run_test("Get Airport by ID (16 - DEL)", "GET", "/api/airports/16", 200)
    run_test("Get Airport by ICAO (VIDP)", "GET", "/api/airports/by-icao/VIDP", 200)
    run_test("Get Nonexistent Airport ID", "GET", "/api/airports/999999", 404)
    run_test("Create Airport - Validation Failure (invalid latitude > 90)", "POST", "/api/airports", 400, {
        "icaoCode": "TEST", "name": "Test Airport", "latitude": 150.0, "longitude": 50.0
    })
    
    # Disposable CRUD
    created_airport = run_test("POST Disposable Airport", "POST", "/api/airports", 201, {
        "icaoCode": "ZZZZ", "iataCode": "ZZZ", "name": "Disposable Test Airport", "city": "Test City",
        "country": "Test Country", "latitude": 12.345678, "longitude": 78.910111, "timeZone": "UTC"
    })
    if created_airport and "airportId" in created_airport:
        disp_id = created_airport["airportId"]
        run_test("PUT Disposable Airport", "PUT", f"/api/airports/{disp_id}", 200, {
            "icaoCode": "ZZZZ", "iataCode": "ZZZ", "name": "Updated Test Airport", "city": "Updated City",
            "country": "Test Country", "latitude": 12.345678, "longitude": 78.910111, "timeZone": "UTC"
        })
        run_test("DELETE Disposable Airport", "DELETE", f"/api/airports/{disp_id}", 204)
        run_test("Verify Deleted Airport 404", "GET", f"/api/airports/{disp_id}", 404)

    # -------------------------------------------------------------
    # 2. Airlines
    # -------------------------------------------------------------
    print("\n--- 2. Airlines API ---")
    airlines = run_test("GetAll Airlines", "GET", "/api/airlines", 200)
    airline_id = airlines["items"][0]["airlineId"] if airlines and airlines.get("items") else 1
    run_test("Get Airline by ID", "GET", f"/api/airlines/{airline_id}", 200)
    run_test("Get Nonexistent Airline ID", "GET", "/api/airlines/999999", 404)
    run_test("Create Airline - Validation Failure (missing name)", "POST", "/api/airlines", 400, {
        "iataCode": "XX"
    })
    
    # Disposable CRUD
    created_airline = run_test("POST Disposable Airline", "POST", "/api/airlines", 201, {
        "name": "Disposable Test Airways", "iataCode": "Z9", "icaoCode": "ZZZ", "country": "Testland"
    })
    if created_airline and "airlineId" in created_airline:
        disp_id = created_airline["airlineId"]
        run_test("PUT Disposable Airline", "PUT", f"/api/airlines/{disp_id}", 200, {
            "name": "Updated Test Airways", "iataCode": "Z9", "icaoCode": "ZZZ", "country": "Testland"
        })
        run_test("DELETE Disposable Airline", "DELETE", f"/api/airlines/{disp_id}", 204)
        run_test("Verify Deleted Airline 404", "GET", f"/api/airlines/{disp_id}", 404)

    # -------------------------------------------------------------
    # 3. Aircraft
    # -------------------------------------------------------------
    print("\n--- 3. Aircraft API ---")
    aircraft = run_test("GetAll Aircraft", "GET", "/api/aircraft", 200)
    aircraft_id = aircraft["items"][0]["aircraftId"] if aircraft and aircraft.get("items") else 1
    run_test("Get Aircraft by ID", "GET", f"/api/aircraft/{aircraft_id}", 200)
    run_test("Get Aircraft by Registration (VT-EXA)", "GET", "/api/aircraft/by-registration/VT-EXA", 200)
    run_test("Get Nonexistent Aircraft ID", "GET", "/api/aircraft/999999", 404)
    run_test("Create Aircraft - Foreign Key Violation (nonexistent airline)", "POST", "/api/aircraft", 409, {
        "registration": "VT-NON", "model": "Test Jet", "airlineId": 999999
    })
    
    # Disposable CRUD
    created_ac = run_test("POST Disposable Aircraft", "POST", "/api/aircraft", 201, {
        "registration": "VT-Z99", "model": "Embraer E190", "manufacturer": "Embraer", "airlineId": airline_id
    })
    if created_ac and "aircraftId" in created_ac:
        disp_id = created_ac["aircraftId"]
        run_test("PUT Disposable Aircraft", "PUT", f"/api/aircraft/{disp_id}", 200, {
            "registration": "VT-Z99", "model": "Embraer E195-E2", "manufacturer": "Embraer", "airlineId": airline_id
        })
        run_test("DELETE Disposable Aircraft", "DELETE", f"/api/aircraft/{disp_id}", 204)
        run_test("Verify Deleted Aircraft 404", "GET", f"/api/aircraft/{disp_id}", 404)

    # -------------------------------------------------------------
    # 4. Routes
    # -------------------------------------------------------------
    print("\n--- 4. Routes API ---")
    routes = run_test("GetAll Routes", "GET", "/api/routes", 200)
    route_id = routes["items"][0]["routeId"] if routes and routes.get("items") else 1
    run_test("Get Route by ID", "GET", f"/api/routes/{route_id}", 200)
    run_test("Find Route (16 -> 17 DEL -> BOM)", "GET", "/api/routes/find?originAirportId=16&destinationAirportId=17", 200)
    run_test("Get Nonexistent Route ID", "GET", "/api/routes/999999", 404)
    run_test("Create Route - Validation Failure (origin == destination)", "POST", "/api/routes", 400, {
        "originAirportId": 16, "destinationAirportId": 16, "distanceKm": 100.0
    })
    
    # Disposable CRUD (e.g. airport 1 DXB -> airport 3 LHR)
    created_route = run_test("POST Disposable Route (DXB -> LHR)", "POST", "/api/routes", 201, {
        "originAirportId": 1, "destinationAirportId": 3, "distanceKm": 5480.00
    })
    if created_route and "routeId" in created_route:
        disp_id = created_route["routeId"]
        run_test("PUT Disposable Route", "PUT", f"/api/routes/{disp_id}", 200, {
            "originAirportId": 1, "destinationAirportId": 3, "distanceKm": 5485.50
        })
        run_test("DELETE Disposable Route", "DELETE", f"/api/routes/{disp_id}", 204)
        run_test("Verify Deleted Route 404", "GET", f"/api/routes/{disp_id}", 404)

    # -------------------------------------------------------------
    # 5. Flight Schedules
    # -------------------------------------------------------------
    print("\n--- 5. Flight Schedules API ---")
    schedules = run_test("GetAll Schedules", "GET", "/api/flight-schedules", 200)
    sched_id = schedules["items"][0]["scheduleId"] if schedules and schedules.get("items") else 1
    run_test("Get Schedule by ID", "GET", f"/api/flight-schedules/{sched_id}", 200)
    run_test("Get Schedules Filtered by Airline", "GET", f"/api/flight-schedules?airlineId={airline_id}", 200)
    run_test("Get Nonexistent Schedule ID", "GET", "/api/flight-schedules/999999", 404)
    run_test("Create Schedule - Validation Failure (arrival before departure)", "POST", "/api/flight-schedules", 400, {
        "flightNumber": "TEST99", "airlineId": airline_id, "routeId": route_id,
        "scheduledDepartureUtc": "2026-10-18T10:00:00Z", "scheduledArrivalUtc": "2026-10-18T08:00:00Z",
        "operatingDays": 127, "effectiveFrom": "2026-01-01"
    })
    
    # Disposable CRUD
    created_sched = run_test("POST Disposable Schedule", "POST", "/api/flight-schedules", 201, {
        "flightNumber": "DISP999", "airlineId": airline_id, "routeId": route_id,
        "scheduledDepartureUtc": "2026-10-18T18:00:00Z", "scheduledArrivalUtc": "2026-10-18T20:15:00Z",
        "operatingDays": 127, "effectiveFrom": "2026-01-01"
    })
    if created_sched and "scheduleId" in created_sched:
        disp_id = created_sched["scheduleId"]
        run_test("PUT Disposable Schedule", "PUT", f"/api/flight-schedules/{disp_id}", 200, {
            "flightNumber": "DISP999", "airlineId": airline_id, "routeId": route_id,
            "scheduledDepartureUtc": "2026-10-18T18:30:00Z", "scheduledArrivalUtc": "2026-10-18T20:45:00Z",
            "operatingDays": 127, "effectiveFrom": "2026-01-01"
        })
        run_test("DELETE Disposable Schedule", "DELETE", f"/api/flight-schedules/{disp_id}", 204)
        run_test("Verify Deleted Schedule 404", "GET", f"/api/flight-schedules/{disp_id}", 404)

    # -------------------------------------------------------------
    # 6. Flights
    # -------------------------------------------------------------
    print("\n--- 6. Flights API ---")
    flights = run_test("GetAll Flights", "GET", "/api/flights", 200)
    run_test("Get Flight by ID (FL-AI101-20261018)", "GET", "/api/flights/FL-AI101-20261018", 200)
    run_test("Get Flights by Status (AIRBORNE)", "GET", "/api/flights/by-status/AIRBORNE", 200)
    run_test("Get Departing Flights (Airport 16 - DEL)", "GET", "/api/flights/departing/16", 200)
    run_test("Get Arriving Flights (Airport 17 - BOM)", "GET", "/api/flights/arriving/17", 200)
    run_test("Get Nonexistent Flight ID", "GET", "/api/flights/NONEXISTENT_FLIGHT_ID", 404)
    run_test("Create Flight - Validation Failure (arrival before departure)", "POST", "/api/flights", 400, {
        "flightId": "FL-INVALID", "airlineId": airline_id, "flightNumber": "INV1",
        "originAirportId": 16, "destinationAirportId": 17,
        "scheduledDepartureUtc": "2026-10-18T12:00:00Z", "scheduledArrivalUtc": "2026-10-18T10:00:00Z"
    })
    
    # Disposable CRUD
    created_flight = run_test("POST Disposable Flight", "POST", "/api/flights", 201, {
        "flightId": "FL-DISP-999", "airlineId": airline_id, "flightNumber": "DISP99",
        "originAirportId": 16, "destinationAirportId": 17,
        "scheduledDepartureUtc": "2026-10-18T20:00:00Z", "scheduledArrivalUtc": "2026-10-18T22:15:00Z",
        "status": "SCHEDULED"
    })
    if created_flight and "flightId" in created_flight:
        disp_id = created_flight["flightId"]
        run_test("PUT Disposable Flight", "PUT", f"/api/flights/{disp_id}", 200, {
            "airlineId": airline_id, "flightNumber": "DISP99",
            "originAirportId": 16, "destinationAirportId": 17,
            "scheduledDepartureUtc": "2026-10-18T20:00:00Z", "scheduledArrivalUtc": "2026-10-18T22:15:00Z",
            "status": "BOARDING", "delayMinutes": 10
        })
        
        # Test FlightState on this disposable flight
        print("\n--- 7. Flight States API ---")
        run_test("GetAll Flight States", "GET", "/api/flight-states", 200)
        run_test("Get Flight State for FL-AI101-20261018", "GET", "/api/flight-states/FL-AI101-20261018", 200)
        run_test("Get Nonexistent Flight State", "GET", "/api/flight-states/NONEXISTENT_STATE", 404)
        run_test("POST/Upsert Disposable Flight State", "POST", "/api/flight-states", 200, {
            "flightId": disp_id, "timestampUtc": "2026-10-18T20:05:00Z",
            "latitude": 28.5665, "longitude": 77.1031, "altitudeFt": 777.0,
            "groundSpeedKt": 0.0, "phase": "GROUND"
        })
        run_test("PUT Disposable Flight State", "PUT", f"/api/flight-states/{disp_id}", 200, {
            "timestampUtc": "2026-10-18T20:10:00Z",
            "latitude": 28.5670, "longitude": 77.1040, "altitudeFt": 1500.0,
            "groundSpeedKt": 150.0, "phase": "TAKEOFF"
        })
        run_test("DELETE Disposable Flight State", "DELETE", f"/api/flight-states/{disp_id}", 204)

        # Test Trajectory Points on this disposable flight
        print("\n--- 8. Flight Trajectory Points API ---")
        run_test("GetAll Trajectory Points", "GET", "/api/flight-trajectory-points", 200)
        run_test("Get Trajectory for FL-AI101-20261018", "GET", "/api/flight-trajectory-points/flight/FL-AI101-20261018?limit=10", 200)
        run_test("Get Nonexistent Trajectory Point ID", "GET", "/api/flight-trajectory-points/999999", 404)
        created_pt = run_test("POST Disposable Trajectory Point", "POST", "/api/flight-trajectory-points", 201, {
            "flightId": disp_id, "timestampUtc": "2026-10-18T20:05:00Z",
            "latitude": 28.5665, "longitude": 77.1031, "altitudeFt": 777.0,
            "groundSpeedKt": 120.0, "phase": "TAKEOFF"
        })
        if created_pt and "trajectoryPointId" in created_pt:
            pt_id = created_pt["trajectoryPointId"]
            run_test("PUT Disposable Trajectory Point", "PUT", f"/api/flight-trajectory-points/{pt_id}", 200, {
                "timestampUtc": "2026-10-18T20:05:00Z", "latitude": 28.5665, "longitude": 77.1031,
                "altitudeFt": 800.0, "groundSpeedKt": 130.0, "phase": "TAKEOFF"
            })
            run_test("DELETE Disposable Trajectory Point", "DELETE", f"/api/flight-trajectory-points/{pt_id}", 204)

        # Test Flight Events on this disposable flight
        print("\n--- 9. Flight Events API ---")
        run_test("GetAll Flight Events", "GET", "/api/flight-events", 200)
        run_test("Get Events for FL-AI101-20261018", "GET", "/api/flight-events/flight/FL-AI101-20261018", 200)
        run_test("Get Nonexistent Flight Event ID", "GET", "/api/flight-events/999999", 404)
        created_ev = run_test("POST Disposable Flight Event", "POST", "/api/flight-events", 201, {
            "flightId": disp_id, "eventType": "DEPARTURE", "timestampUtc": "2026-10-18T20:05:00Z",
            "description": "Test flight departure", "metadataJson": "{\"test\": true}"
        })
        if created_ev and "eventId" in created_ev:
            ev_id = created_ev["eventId"]
            run_test("PUT Disposable Flight Event", "PUT", f"/api/flight-events/{ev_id}", 200, {
                "eventType": "DEPARTURE", "description": "Updated departure description"
            })
            run_test("DELETE Disposable Flight Event", "DELETE", f"/api/flight-events/{ev_id}", 204)

        # Now clean up disposable flight
        run_test("DELETE Disposable Flight", "DELETE", f"/api/flights/{disp_id}", 204)
        run_test("Verify Deleted Flight 404", "GET", f"/api/flights/{disp_id}", 404)

    # -------------------------------------------------------------
    # 10. Weather Events
    # -------------------------------------------------------------
    print("\n--- 10. Weather Events API ---")
    weather = run_test("GetAll Weather Events", "GET", "/api/weather-events", 200)
    run_test("Get Weather Events Filtered by Severity (>= 3)", "GET", "/api/weather-events?minSeverity=3", 200)
    w_id = weather["items"][0]["weatherEventId"] if weather and weather.get("items") else 1
    run_test("Get Weather Event by ID", "GET", f"/api/weather-events/{w_id}", 200)
    run_test("Get Nonexistent Weather Event ID", "GET", "/api/weather-events/999999", 404)
    run_test("Create Weather Event - Validation Failure (end before start)", "POST", "/api/weather-events", 400, {
        "eventType": "TEST", "severity": 3, "centerLatitude": 20.0, "centerLongitude": 75.0,
        "radiusKm": 50.0, "startTimeUtc": "2026-10-18T12:00:00Z", "endTimeUtc": "2026-10-18T10:00:00Z"
    })
    
    # Disposable CRUD
    created_w = run_test("POST Disposable Weather Event", "POST", "/api/weather-events", 201, {
        "eventType": "FOG", "severity": 1, "description": "Dense ground fog test",
        "centerLatitude": 28.5665, "centerLongitude": 77.1031, "radiusKm": 25.0,
        "startTimeUtc": "2026-10-18T22:00:00Z", "endTimeUtc": "2026-10-19T02:00:00Z"
    })
    if created_w and "weatherEventId" in created_w:
        disp_id = created_w["weatherEventId"]
        run_test("PUT Disposable Weather Event", "PUT", f"/api/weather-events/{disp_id}", 200, {
            "eventType": "FOG", "severity": 2, "description": "Updated moderate fog test",
            "centerLatitude": 28.5665, "centerLongitude": 77.1031, "radiusKm": 30.0,
            "startTimeUtc": "2026-10-18T22:00:00Z", "endTimeUtc": "2026-10-19T03:00:00Z"
        })
        run_test("DELETE Disposable Weather Event", "DELETE", f"/api/weather-events/{disp_id}", 204)
        run_test("Verify Deleted Weather Event 404", "GET", f"/api/weather-events/{disp_id}", 404)

    # -------------------------------------------------------------
    # Summary
    # -------------------------------------------------------------
    passed_count = sum(1 for t in test_results if t["passed"])
    failed_count = sum(1 for t in test_results if not t["passed"])
    total_count = len(test_results)
    
    print("\n" + "=" * 80)
    print(f"Test Run Complete: {passed_count}/{total_count} Passed ({failed_count} Failed)")
    print("=" * 80)
    
    if failed_count > 0:
        print("\nFailed Tests:")
        for t in test_results:
            if not t["passed"]:
                print(f"- {t['method']} {t['path']} ({t['name']}): Expected {t['expected']}, got {t['actual']}")
        sys.exit(1)
    else:
        print("\nAll API tests PASSED successfully!")
        sys.exit(0)

if __name__ == "__main__":
    main()
