import unittest
from v6_simulation.config import AIRPORTS, ROUTES, EXPANSION_ROUTES, INTERNATIONAL_AIRPORT_ROWS, INTERNATIONAL_EXPANSION_ROWS
from v6_simulation.scheduler import build_base_week, build_expansion_schedule
class InternationalRoutesTests(unittest.TestCase):
 def test_international_airports_have_india_routes_in_both_directions(self):
  self.assertGreaterEqual(len(INTERNATIONAL_AIRPORT_ROWS),10)
  for code,*_ in INTERNATIONAL_AIRPORT_ROWS:
   self.assertTrue(any(r.origin==code and AIRPORTS[r.destination].country=='IN' for r in ROUTES))
   self.assertTrue(any(r.destination==code and AIRPORTS[r.origin].country=='IN' for r in ROUTES))
  self.assertTrue(all(AIRPORTS[r.origin].country=='IN' or AIRPORTS[r.destination].country=='IN' for r in ROUTES))
 def test_international_flights_are_scheduled(self):
  flights=build_base_week(traffic_multiplier=4)
  self.assertTrue(any(AIRPORTS[f.destination].country!='IN' for f in flights))
  self.assertTrue(any(AIRPORTS[f.origin].country!='IN' for f in flights))
 def test_new_airports_have_india_links_without_changing_base_routes(self):
  self.assertEqual(len(INTERNATIONAL_EXPANSION_ROWS), 60)
  self.assertEqual(len({row[0] for row in INTERNATIONAL_EXPANSION_ROWS}), 60)
  self.assertEqual(len(ROUTES), 311)
  for code,*_ in INTERNATIONAL_EXPANSION_ROWS:
   self.assertTrue(any(r.origin==code and AIRPORTS[r.destination].country=='IN' for r in EXPANSION_ROUTES), code)
   self.assertTrue(any(r.destination==code and AIRPORTS[r.origin].country=='IN' for r in EXPANSION_ROUTES), code)
 def test_expansion_schedule_covers_all_airports_with_stable_unique_ids(self):
  from datetime import datetime, timezone
  start=datetime(2026,12,7,tzinfo=timezone.utc)
  flights=build_expansion_schedule(start, prefix='rtest')
  self.assertEqual(len({f.flight_id for f in flights}),len(flights))
  self.assertEqual([f.flight_id for f in flights], [f.flight_id for f in build_expansion_schedule(start, prefix='rtest')])
  for code,*_ in INTERNATIONAL_EXPANSION_ROWS:
   self.assertTrue(any(f.origin==code for f in flights), code)
   self.assertTrue(any(f.destination==code for f in flights), code)
 def test_expansion_departures_align_with_fractional_tick_phase(self):
  from datetime import datetime, timezone
  start=datetime(2026,12,7,6,4,57,306106,tzinfo=timezone.utc)
  for f in build_expansion_schedule(start, days=1):
   self.assertEqual((f.actual_departure-start).total_seconds() % 10, 0)
