from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock
import unittest

from v6_simulation.config import AIRPORTS
from v6_simulation.route_capacity import route_conflicts
from v6_simulation.scheduler import build_base_week
from v6_simulation.traffic_control import HOLD_MINUTES, TrafficRegulator, validate_range


class FakeAgent:
    def __init__(self, flights, now):
        self.engine = SimpleNamespace(now=now, simulation_step_seconds=10, tick_number=42,
                                      flights={f.flight_id: f for f in flights},
                                      states={}, completed=set())
        self.predictor = SimpleNamespace(states={})
        self.publisher = Mock()
        self.flight_prefix = "rtest"
        self.run_id = "run"
        self.posted = []
        self.traffic = TrafficRegulator(self)

    def _seed(self, flight):
        return ("state", flight.flight_id), ("v5", flight.flight_id)

    def _post(self, path, body):
        self.posted.append((path, body))


class TestTrafficRange(unittest.TestCase):
    def setUp(self):
        week = sorted(build_base_week("2026-09-07"), key=lambda f: f.actual_departure)
        self.t0 = week[0].actual_departure
        # Five flights already airborne on distinct routes, three due next tick.
        routes, flights = set(), []
        for f in week:
            key = (f.origin, f.destination)
            if key in routes:
                continue
            routes.add(key)
            flights.append(f)
            if len(flights) == 8:
                break
        airborne = [replace(f, flight_id=f"A{i}", actual_departure=self.t0 - timedelta(minutes=30),
                            actual_arrival=self.t0 + timedelta(hours=2)) for i, f in enumerate(flights[:5])]
        due = [replace(f, flight_id=f"D{i}", actual_departure=self.t0 + timedelta(seconds=10),
                       actual_arrival=self.t0 + timedelta(hours=1)) for i, f in enumerate(flights[5:])]
        self.agent = FakeAgent(airborne + due, self.t0)

    def test_validation(self):
        self.assertEqual(validate_range({"min": 100, "max": 125}), (100, 125))
        self.assertIsNone(validate_range({"enabled": False}))
        for bad in ({"min": 130, "max": 125}, {"min": -1, "max": 5}, {"min": 1, "max": 999}, {"min": "1", "max": 5}):
            with self.assertRaises(ValueError):
                validate_range(bad)

    def test_off_by_default_changes_nothing(self):
        self.agent.traffic.regulate()
        self.assertEqual(self.agent.traffic.airborne, 5)
        self.assertEqual(self.agent.posted, [])

    def test_holds_departures_beyond_maximum(self):
        self.agent.traffic.range = (0, 6)
        self.agent.traffic.regulate()
        flights = self.agent.engine.flights
        held = [f for f in flights.values() if f.flight_id.startswith("D") and f.delay_minutes >= HOLD_MINUTES]
        on_time = [f for f in flights.values() if f.flight_id.startswith("D") and f.delay_minutes == 0]
        self.assertEqual(len(on_time), 1)          # 5 airborne + 1 departing = max 6
        self.assertEqual(len(held), 2)
        for f in held:
            self.assertGreaterEqual(f.actual_departure, self.t0 + timedelta(seconds=10) + timedelta(minutes=HOLD_MINUTES))
            self.assertEqual(self.agent.engine.states[f.flight_id], ("state", f.flight_id))
        path, body = self.agent.posted[0]
        self.assertEqual(path, "/api/simulation-control/worker/flight-times")
        self.assertEqual(len(body["changes"]), 2)
        self.assertFalse(route_conflicts(list(flights.values())))

    def test_adds_india_related_flights_below_minimum(self):
        self.agent.traffic.range = (20, 40)
        self.agent.traffic.regulate()
        added = [f for f in self.agent.engine.flights.values() if "TRF" in f.flight_id]
        self.assertEqual(len(added), 4)            # bounded ramp per tick
        for f in added:
            self.assertTrue(f.flight_id.startswith("rtest-TRF-"))
            self.assertTrue("IN" in (AIRPORTS[f.origin].country, AIRPORTS[f.destination].country))
            self.assertGreater(f.actual_departure, self.t0 + timedelta(minutes=1))
            self.assertIn(f.flight_id, self.agent.predictor.states)
        self.assertEqual(self.agent.publisher.provision.call_count, 4)
        self.assertFalse(route_conflicts(list(self.agent.engine.flights.values())))

    def test_within_range_does_nothing(self):
        self.agent.traffic.range = (5, 20)
        self.agent.traffic.regulate()
        self.assertEqual(self.agent.posted, [])
        self.agent.publisher.provision.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class TestAirportSpacing(unittest.TestCase):
    def test_due_flight_is_held_if_same_route_departed_within_an_hour(self):
        week = sorted(build_base_week("2026-09-07"), key=lambda f: f.actual_departure)
        now = week[0].actual_departure
        earlier = replace(week[0], flight_id="EARLIER", actual_departure=now-timedelta(minutes=10), actual_arrival=now+timedelta(hours=2))
        later = replace(week[0], flight_id="LATER", actual_departure=now+timedelta(seconds=10), actual_arrival=now+timedelta(hours=2))
        agent = FakeAgent([earlier, later], now)
        agent.traffic.regulate()
        self.assertGreaterEqual(agent.engine.flights["LATER"].actual_departure-earlier.actual_departure, timedelta(minutes=60))
        self.assertEqual(agent.engine.flights["EARLIER"].actual_departure, earlier.actual_departure)

    def test_added_flights_from_one_airport_are_spaced(self):
        from collections import defaultdict
        week = sorted(build_base_week("2026-09-07"), key=lambda f: f.actual_departure)
        agent = FakeAgent([], week[0].actual_departure)
        agent.traffic.range = (200, 250)
        for tick in range(40):
            agent.engine.tick_number = tick
            agent.traffic.regulate()
        by_origin = defaultdict(list)
        for f in agent.engine.flights.values():
            by_origin[f.origin].append(f.actual_departure)
        self.assertGreater(len(agent.engine.flights), 20)
        for origin, times in by_origin.items():
            times.sort()
            for a, b in zip(times, times[1:]):
                self.assertGreaterEqual(b - a, timedelta(minutes=2), origin)
