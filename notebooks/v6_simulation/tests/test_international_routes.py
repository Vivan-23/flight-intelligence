import unittest
from v6_simulation.config import AIRPORTS, ROUTES, INTERNATIONAL_AIRPORT_ROWS
from v6_simulation.scheduler import build_base_week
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
