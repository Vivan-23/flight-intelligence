from datetime import timedelta
import unittest
from v6_simulation.scheduler import build_base_week
from v6_simulation.validator import validate_schedule

class TrafficTests(unittest.TestCase):
    def test_high_traffic_schedule_is_valid_and_near_target(self):
        flights = build_base_week("2026-11-30", traffic_multiplier=6)
        report = validate_schedule(flights)
        self.assertTrue(report.ok, report.errors[:10])
        start = flights[0].scheduled_departure.replace(hour=0, minute=0, second=0)
        samples = [sum(f.actual_departure <= start + timedelta(minutes=minute) < f.actual_arrival for f in flights) for minute in range(0, 1440, 10)]
        active = [n for n in samples if n]
        self.assertGreater(sum(active) / len(active), 40)
        self.assertLess(sum(active) / len(active), 55)
        self.assertEqual(len({f.flight_id for f in flights}), len(flights))
    def test_invalid_multipliers_are_rejected(self):
        for n in (0, 9, -1):
            with self.assertRaises(ValueError): build_base_week(traffic_multiplier=n)
