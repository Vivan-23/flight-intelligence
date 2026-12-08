import unittest
from datetime import datetime, timezone

import pandas as pd

from v6_simulation.realtime import (
    DEFAULT_HORIZON_SECONDS,
    DEFAULT_INTERVAL_SECONDS,
    RealtimeWorld,
    resample_trajectory,
)
from v6_simulation.scheduler import build_base_week


class TestRealtime(unittest.TestCase):
    def make_trajectory(self):
        return pd.DataFrame(
            {
                "timestamp_utc": pd.to_datetime([
                    "2026-09-07T10:00:00Z",
                    "2026-09-07T10:00:20Z",
                ]),
                "latitude": [19.0, 19.2],
                "longitude": [72.0, 72.2],
                "altitude_ft": [10000, 11000],
                "ground_speed_kt": [400, 410],
                "vertical_rate_fpm": [1000, 500],
                "acceleration_kt_per_sec": [0.1, 0.0],
                "turn_rate_deg_per_sec": [0.0, 1.0],
                "track_sin": [0.0, 1.0],
                "track_cos": [1.0, 0.0],
                "phase": ["climb", "enroute"],
            }
        )

    def test_resampling_is_fixed_five_seconds(self):
        points = resample_trajectory(self.make_trajectory(), 5)
        self.assertEqual(len(points), 5)
        times = [pd.Timestamp(p["timestamp"]) for p in points]
        self.assertEqual(
            [int((b - a).total_seconds()) for a, b in zip(times, times[1:])],
            [5, 5, 5, 5],
        )

    def test_snapshot_has_frontend_contract(self):
        flight = build_base_week("2026-09-07")[0]
        # Align actual departure with our synthetic trajectory for this test.
        world = RealtimeWorld(
            [flight],
            {flight.flight_id: self.make_trajectory()},
            now=datetime(2026, 9, 7, 10, 0, tzinfo=timezone.utc),
        )
        payload = world.get_flight(flight.flight_id)
        self.assertIsNotNone(payload)
        self.assertIn("current", payload)
        self.assertIn("prediction", payload)
        self.assertEqual(payload["prediction"]["interval_seconds"], DEFAULT_INTERVAL_SECONDS)
        self.assertEqual(payload["prediction"]["horizon_seconds"], DEFAULT_HORIZON_SECONDS)
        self.assertEqual(len(payload["prediction"]["points"]), 4)
        self.assertIn("track_deg", payload["current"])
        self.assertIn("timestamp", payload["current"])

    def test_tick_advances_without_rebuilding_trajectory(self):
        flight = build_base_week("2026-09-07")[0]
        world = RealtimeWorld(
            [flight],
            {flight.flight_id: self.make_trajectory()},
            now=datetime(2026, 9, 7, 10, 0, tzinfo=timezone.utc),
        )
        before = world.get_flight(flight.flight_id)
        after = world.tick(5)[0]
        self.assertNotEqual(before["timestamp"], after["timestamp"])
        self.assertEqual(after["prediction"]["interval_seconds"], 5)

    def test_scheduled_flight_without_trajectory_is_safe(self):
        flight = build_base_week("2026-09-07")[0]
        world = RealtimeWorld(
            [flight],
            now=flight.scheduled_departure - __import__("datetime").timedelta(minutes=5),
        )
        payload = world.get_flight(flight.flight_id)
        self.assertEqual(payload["status"], "SCHEDULED")
        self.assertEqual(payload["current"]["latitude"], 28.5562)
        self.assertEqual(payload["current"]["longitude"], 77.1)
        self.assertEqual(payload["prediction"]["points"], [])


if __name__ == "__main__":
    unittest.main()
