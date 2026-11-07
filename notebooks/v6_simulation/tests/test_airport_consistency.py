import unittest
import airportsdata
from v6_simulation.config import AIRPORTS, ROUTES, _haversine, Airport
from v5_seed_builder import _airport_coordinates

class AirportConsistencyTests(unittest.TestCase):
    def test_all_airports_match_reference_and_seed(self):
        reference = airportsdata.load("ICAO")
        for code, airport in AIRPORTS.items():
            with self.subTest(code=code):
                self.assertIn(code, reference)
                row = reference[code]
                self.assertLess(_haversine(airport, Airport(code, row["name"], row["lat"], row["lon"])), 2)
                self.assertEqual(_airport_coordinates(code), (airport.lat, airport.lon))
    def test_routes_resolve_to_catalogue(self):
        for route in ROUTES:
            self.assertIn(route.origin, AIRPORTS)
            self.assertIn(route.destination, AIRPORTS)
            self.assertGreater(route.distance_km, 0)

class NetworkCoverageTests(unittest.TestCase):
    def test_domestic_airports_have_inbound_and_outbound_routes(self):
        domestic = [a for a in AIRPORTS.values() if a.country == "IN"]
        self.assertEqual(len(domestic), 45)
        for airport in domestic:
            with self.subTest(airport=airport.icao):
                self.assertTrue(any(r.origin == airport.icao for r in ROUTES))
                self.assertTrue(any(r.destination == airport.icao for r in ROUTES))

