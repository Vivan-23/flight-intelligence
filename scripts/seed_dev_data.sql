-- ============================================================================
-- Flight Intelligence - Development Seed Data Script
-- Idempotent, safe, respects foreign keys, identity sequences, and check constraints.
-- ============================================================================

BEGIN;

-- 1. Ensure 3 primary reference airports exist (VIDP, VABB, VOBL)
-- Note: airports 1..30 were already imported; this ensures they are present or creates them.
INSERT INTO public.airports (icao_code, iata_code, name, city, country, latitude, longitude, time_zone, elevation_ft)
VALUES
  ('VIDP', 'DEL', 'Indira Gandhi International Airport', 'New Delhi', 'India', 28.566500, 77.103104, 'Asia/Kolkata', 777),
  ('VABB', 'BOM', 'Chhatrapati Shivaji International Airport', 'Mumbai', 'India', 19.088699, 72.867897, 'Asia/Kolkata', 39),
  ('VOBL', 'BLR', 'Kempegowda International Airport', 'Bangalore', 'India', 13.197900, 77.706299, 'Asia/Kolkata', 3000)
ON CONFLICT (icao_code) DO UPDATE SET
  name = EXCLUDED.name,
  city = EXCLUDED.city,
  country = EXCLUDED.country,
  latitude = EXCLUDED.latitude,
  longitude = EXCLUDED.longitude,
  time_zone = EXCLUDED.time_zone,
  elevation_ft = EXCLUDED.elevation_ft;

-- 2. Insert 2 Airlines (Air India, IndiGo)
INSERT INTO public.airlines (name, iata_code, icao_code, country)
VALUES
  ('Air India', 'AI', 'AIC', 'India'),
  ('IndiGo', '6E', 'IGO', 'India')
ON CONFLICT (icao_code) DO UPDATE SET
  name = EXCLUDED.name,
  iata_code = EXCLUDED.iata_code,
  country = EXCLUDED.country;

-- 3. Insert 3 Aircraft
INSERT INTO public.aircraft (registration, model, manufacturer, airline_id)
SELECT 'VT-EXA', 'Airbus A320-251N', 'Airbus', airline_id FROM public.airlines WHERE icao_code = 'AIC'
ON CONFLICT (registration) DO UPDATE SET
  model = EXCLUDED.model,
  manufacturer = EXCLUDED.manufacturer,
  airline_id = EXCLUDED.airline_id;

INSERT INTO public.aircraft (registration, model, manufacturer, airline_id)
SELECT 'VT-IFP', 'Airbus A321-271NX', 'Airbus', airline_id FROM public.airlines WHERE icao_code = 'IGO'
ON CONFLICT (registration) DO UPDATE SET
  model = EXCLUDED.model,
  manufacturer = EXCLUDED.manufacturer,
  airline_id = EXCLUDED.airline_id;

INSERT INTO public.aircraft (registration, model, manufacturer, airline_id)
SELECT 'VT-ANB', 'Boeing 787-8 Dreamliner', 'Boeing', airline_id FROM public.airlines WHERE icao_code = 'AIC'
ON CONFLICT (registration) DO UPDATE SET
  model = EXCLUDED.model,
  manufacturer = EXCLUDED.manufacturer,
  airline_id = EXCLUDED.airline_id;

-- 4. Insert 2 Routes (DEL -> BOM, BOM -> BLR)
INSERT INTO public.routes (origin_airport_id, destination_airport_id, distance_km)
SELECT a1.airport_id, a2.airport_id, 1148.00
FROM public.airports a1, public.airports a2
WHERE a1.icao_code = 'VIDP' AND a2.icao_code = 'VABB'
ON CONFLICT (origin_airport_id, destination_airport_id) DO UPDATE SET
  distance_km = EXCLUDED.distance_km;

INSERT INTO public.routes (origin_airport_id, destination_airport_id, distance_km)
SELECT a1.airport_id, a2.airport_id, 842.00
FROM public.airports a1, public.airports a2
WHERE a1.icao_code = 'VABB' AND a2.icao_code = 'VOBL'
ON CONFLICT (origin_airport_id, destination_airport_id) DO UPDATE SET
  distance_km = EXCLUDED.distance_km;

-- 5. Insert 2 Flight Schedules
-- Schedule 1: AI101 (DEL -> BOM)
DO $$
DECLARE
  v_airline_id INT;
  v_aircraft_id INT;
  v_route_id INT;
BEGIN
  SELECT airline_id INTO v_airline_id FROM public.airlines WHERE icao_code = 'AIC';
  SELECT aircraft_id INTO v_aircraft_id FROM public.aircraft WHERE registration = 'VT-EXA';
  SELECT r.route_id INTO v_route_id
  FROM public.routes r
  JOIN public.airports o ON r.origin_airport_id = o.airport_id
  JOIN public.airports d ON r.destination_airport_id = d.airport_id
  WHERE o.icao_code = 'VIDP' AND d.icao_code = 'VABB';

  IF NOT EXISTS (SELECT 1 FROM public.flight_schedules WHERE flight_number = 'AI101' AND airline_id = v_airline_id) THEN
    INSERT INTO public.flight_schedules (flight_number, airline_id, aircraft_id, route_id, scheduled_departure_utc, scheduled_arrival_utc, operating_days, effective_from, effective_to)
    VALUES ('AI101', v_airline_id, v_aircraft_id, v_route_id, '2026-10-18 08:00:00+00', '2026-10-18 10:15:00+00', 127, '2026-01-01', '2026-12-31');
  END IF;
END $$;

-- Schedule 2: 6E202 (BOM -> BLR)
DO $$
DECLARE
  v_airline_id INT;
  v_aircraft_id INT;
  v_route_id INT;
BEGIN
  SELECT airline_id INTO v_airline_id FROM public.airlines WHERE icao_code = 'IGO';
  SELECT aircraft_id INTO v_aircraft_id FROM public.aircraft WHERE registration = 'VT-IFP';
  SELECT r.route_id INTO v_route_id
  FROM public.routes r
  JOIN public.airports o ON r.origin_airport_id = o.airport_id
  JOIN public.airports d ON r.destination_airport_id = d.airport_id
  WHERE o.icao_code = 'VABB' AND d.icao_code = 'VOBL';

  IF NOT EXISTS (SELECT 1 FROM public.flight_schedules WHERE flight_number = '6E202' AND airline_id = v_airline_id) THEN
    INSERT INTO public.flight_schedules (flight_number, airline_id, aircraft_id, route_id, scheduled_departure_utc, scheduled_arrival_utc, operating_days, effective_from, effective_to)
    VALUES ('6E202', v_airline_id, v_aircraft_id, v_route_id, '2026-10-18 11:30:00+00', '2026-10-18 13:10:00+00', 127, '2026-01-01', '2026-12-31');
  END IF;
END $$;

-- 6. Insert 3 Flights
-- Flight 1: Active flight enroute DEL -> BOM
DO $$
DECLARE
  v_sched_id INT;
  v_airline_id INT;
  v_aircraft_id INT;
  v_orig_id INT;
  v_dest_id INT;
  v_route_id INT;
BEGIN
  SELECT schedule_id, airline_id, aircraft_id, route_id INTO v_sched_id, v_airline_id, v_aircraft_id, v_route_id
  FROM public.flight_schedules WHERE flight_number = 'AI101' LIMIT 1;
  SELECT airport_id INTO v_orig_id FROM public.airports WHERE icao_code = 'VIDP';
  SELECT airport_id INTO v_dest_id FROM public.airports WHERE icao_code = 'VABB';

  INSERT INTO public.flights (
    flight_id, schedule_id, base_flight_id, airline_id, aircraft_id, flight_number,
    origin_airport_id, destination_airport_id, route_id, scheduled_departure_utc,
    scheduled_arrival_utc, actual_departure_utc, actual_arrival_utc, status,
    delay_minutes, is_extra_flight, is_rerouted, created_at_utc
  )
  VALUES (
    'FL-AI101-20261018', v_sched_id, NULL, v_airline_id, v_aircraft_id, 'AI101',
    v_orig_id, v_dest_id, v_route_id, '2026-10-18 08:00:00+00',
    '2026-10-18 10:15:00+00', '2026-10-18 08:05:00+00', NULL, 'AIRBORNE',
    5, false, false, now()
  )
  ON CONFLICT (flight_id) DO UPDATE SET
    status = EXCLUDED.status,
    delay_minutes = EXCLUDED.delay_minutes;
END $$;

-- Flight 2: Scheduled flight BOM -> BLR
DO $$
DECLARE
  v_sched_id INT;
  v_airline_id INT;
  v_aircraft_id INT;
  v_orig_id INT;
  v_dest_id INT;
  v_route_id INT;
BEGIN
  SELECT schedule_id, airline_id, aircraft_id, route_id INTO v_sched_id, v_airline_id, v_aircraft_id, v_route_id
  FROM public.flight_schedules WHERE flight_number = '6E202' LIMIT 1;
  SELECT airport_id INTO v_orig_id FROM public.airports WHERE icao_code = 'VABB';
  SELECT airport_id INTO v_dest_id FROM public.airports WHERE icao_code = 'VOBL';

  INSERT INTO public.flights (
    flight_id, schedule_id, base_flight_id, airline_id, aircraft_id, flight_number,
    origin_airport_id, destination_airport_id, route_id, scheduled_departure_utc,
    scheduled_arrival_utc, actual_departure_utc, actual_arrival_utc, status,
    delay_minutes, is_extra_flight, is_rerouted, created_at_utc
  )
  VALUES (
    'FL-6E202-20261018', v_sched_id, NULL, v_airline_id, v_aircraft_id, '6E202',
    v_orig_id, v_dest_id, v_route_id, '2026-10-18 11:30:00+00',
    '2026-10-18 13:10:00+00', NULL, NULL, 'SCHEDULED',
    0, false, false, now()
  )
  ON CONFLICT (flight_id) DO UPDATE SET
    status = EXCLUDED.status,
    delay_minutes = EXCLUDED.delay_minutes;
END $$;

-- Flight 3: Extra return flight BOM -> DEL linked to Flight 1 as base_flight
DO $$
DECLARE
  v_airline_id INT;
  v_aircraft_id INT;
  v_orig_id INT;
  v_dest_id INT;
BEGIN
  SELECT airline_id INTO v_airline_id FROM public.airlines WHERE icao_code = 'AIC';
  SELECT aircraft_id INTO v_aircraft_id FROM public.aircraft WHERE registration = 'VT-ANB';
  SELECT airport_id INTO v_orig_id FROM public.airports WHERE icao_code = 'VABB';
  SELECT airport_id INTO v_dest_id FROM public.airports WHERE icao_code = 'VIDP';

  INSERT INTO public.flights (
    flight_id, schedule_id, base_flight_id, airline_id, aircraft_id, flight_number,
    origin_airport_id, destination_airport_id, route_id, scheduled_departure_utc,
    scheduled_arrival_utc, actual_departure_utc, actual_arrival_utc, status,
    delay_minutes, is_extra_flight, is_rerouted, created_at_utc
  )
  VALUES (
    'FL-AI102-20261018', NULL, 'FL-AI101-20261018', v_airline_id, v_aircraft_id, 'AI102',
    v_orig_id, v_dest_id, NULL, '2026-10-18 14:00:00+00',
    '2026-10-18 16:15:00+00', NULL, NULL, 'SCHEDULED',
    0, true, false, now()
  )
  ON CONFLICT (flight_id) DO UPDATE SET
    status = EXCLUDED.status,
    base_flight_id = EXCLUDED.base_flight_id;
END $$;

-- 7. Insert Flight States (single-state per flight)
INSERT INTO public.flight_states (
  flight_id, timestamp_utc, latitude, longitude, altitude_ft, ground_speed_kt,
  vertical_rate_fpm, track_deg, acceleration_kt_per_sec, turn_rate_deg_per_sec, phase
)
VALUES
  ('FL-AI101-20261018', '2026-10-18 09:10:00+00', 24.120500, 75.340200, 34000.00, 450.00, 0.00, 198.500, 0.00000, 0.00000, 'ENROUTE'),
  ('FL-6E202-20261018', '2026-10-18 11:00:00+00', 19.088699, 72.867897, 39.00, 0.00, 0.00, 0.000, 0.00000, 0.00000, 'GROUND')
ON CONFLICT (flight_id) DO UPDATE SET
  timestamp_utc = EXCLUDED.timestamp_utc,
  latitude = EXCLUDED.latitude,
  longitude = EXCLUDED.longitude,
  altitude_ft = EXCLUDED.altitude_ft,
  ground_speed_kt = EXCLUDED.ground_speed_kt,
  vertical_rate_fpm = EXCLUDED.vertical_rate_fpm,
  track_deg = EXCLUDED.track_deg,
  phase = EXCLUDED.phase;

-- 8. Insert Trajectory Points for Flight 1 (FL-AI101-20261018)
INSERT INTO public.flight_trajectory_points (
  flight_id, timestamp_utc, latitude, longitude, altitude_ft, ground_speed_kt,
  vertical_rate_fpm, track_deg, acceleration_kt_per_sec, turn_rate_deg_per_sec, phase
)
VALUES
  ('FL-AI101-20261018', '2026-10-18 08:05:00+00', 28.566500, 77.103104, 777.00, 140.00, 1800.00, 260.000, 0.00000, 0.00000, 'TAKEOFF'),
  ('FL-AI101-20261018', '2026-10-18 08:20:00+00', 27.200000, 76.500000, 18000.00, 320.00, 1200.00, 205.000, 0.00000, 0.00000, 'CLIMB'),
  ('FL-AI101-20261018', '2026-10-18 08:45:00+00', 25.500000, 75.800000, 34000.00, 450.00, 0.00, 198.500, 0.00000, 0.00000, 'ENROUTE'),
  ('FL-AI101-20261018', '2026-10-18 09:10:00+00', 24.120500, 75.340200, 34000.00, 450.00, 0.00, 198.500, 0.00000, 0.00000, 'ENROUTE')
ON CONFLICT (flight_id, timestamp_utc) DO UPDATE SET
  altitude_ft = EXCLUDED.altitude_ft,
  ground_speed_kt = EXCLUDED.ground_speed_kt,
  phase = EXCLUDED.phase;

-- 9. Insert Flight Events for Flight 1 (FL-AI101-20261018)
INSERT INTO public.flight_events (flight_id, event_type, timestamp_utc, description, metadata_json)
SELECT 'FL-AI101-20261018', 'DEPARTURE', '2026-10-18 08:05:00+00', 'Flight airborne from runway 29R at DEL', '{"runway": "29R", "gate": "T3-42"}'::jsonb
WHERE NOT EXISTS (
  SELECT 1 FROM public.flight_events WHERE flight_id = 'FL-AI101-20261018' AND event_type = 'DEPARTURE'
);

INSERT INTO public.flight_events (flight_id, event_type, timestamp_utc, description, metadata_json)
SELECT 'FL-AI101-20261018', 'STATUS_CHANGE', '2026-10-18 08:45:00+00', 'Cruising level FL340 reached', '{"assigned_flight_level": 340, "squawk": "4215"}'::jsonb
WHERE NOT EXISTS (
  SELECT 1 FROM public.flight_events WHERE flight_id = 'FL-AI101-20261018' AND event_type = 'STATUS_CHANGE'
);

-- 10. Insert Weather Events
INSERT INTO public.weather_events (event_type, severity, description, center_latitude, center_longitude, radius_km, start_time_utc, end_time_utc)
SELECT 'THUNDERSTORM', 4, 'Severe convective thunderstorms with tops above FL400', 19.500000, 74.200000, 85.00, '2026-10-18 07:00:00+00', '2026-10-18 12:00:00+00'
WHERE NOT EXISTS (
  SELECT 1 FROM public.weather_events WHERE event_type = 'THUNDERSTORM' AND start_time_utc = '2026-10-18 07:00:00+00'
);

INSERT INTO public.weather_events (event_type, severity, description, center_latitude, center_longitude, radius_km, start_time_utc, end_time_utc)
SELECT 'TURBULENCE', 2, 'Moderate clear air turbulence reported between FL320 and FL360', 23.800000, 75.900000, 120.00, '2026-10-18 08:30:00+00', '2026-10-18 11:00:00+00'
WHERE NOT EXISTS (
  SELECT 1 FROM public.weather_events WHERE event_type = 'TURBULENCE' AND start_time_utc = '2026-10-18 08:30:00+00'
);

-- 11. Synchronize identity sequences
SELECT setval(pg_get_serial_sequence('public.airports', 'airport_id'), (SELECT COALESCE(MAX(airport_id), 1) FROM public.airports));
SELECT setval(pg_get_serial_sequence('public.airlines', 'airline_id'), (SELECT COALESCE(MAX(airline_id), 1) FROM public.airlines));
SELECT setval(pg_get_serial_sequence('public.aircraft', 'aircraft_id'), (SELECT COALESCE(MAX(aircraft_id), 1) FROM public.aircraft));
SELECT setval(pg_get_serial_sequence('public.routes', 'route_id'), (SELECT COALESCE(MAX(route_id), 1) FROM public.routes));
SELECT setval(pg_get_serial_sequence('public.flight_schedules', 'schedule_id'), (SELECT COALESCE(MAX(schedule_id), 1) FROM public.flight_schedules));
SELECT setval(pg_get_serial_sequence('public.flight_trajectory_points', 'trajectory_point_id'), (SELECT COALESCE(MAX(trajectory_point_id), 1) FROM public.flight_trajectory_points));
SELECT setval(pg_get_serial_sequence('public.flight_events', 'event_id'), (SELECT COALESCE(MAX(event_id), 1) FROM public.flight_events));
SELECT setval(pg_get_serial_sequence('public.weather_events', 'weather_event_id'), (SELECT COALESCE(MAX(weather_event_id), 1) FROM public.weather_events));

COMMIT;
