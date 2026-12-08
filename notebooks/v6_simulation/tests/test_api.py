import unittest
from datetime import datetime, timezone

import pandas as pd
from fastapi import HTTPException

from v6_simulation.api import create_app
from v6_simulation.realtime import RealtimeWorld
from v6_simulation.scheduler import build_base_week


class TestAPI(unittest.TestCase):
    def setUp(self):
        flight = build_base_week("2026-09-07")[0]
        trajectory = pd.DataFrame(
            {
                "timestamp_utc": pd.to_datetime([
                    "2026-09-07T10:00:00Z",
                    "2026-09-07T10:01:00Z",
                ]),
                "latitude": [19.0, 19.1],
                "longitude": [72.0, 72.1],
                "altitude_ft": [10000, 11000],
                "ground_speed_kt": [400, 410],
                "vertical_rate_fpm": [1000, 500],
                "acceleration_kt_per_sec": [0.1, 0.0],
                "turn_rate_deg_per_sec": [0.0, 0.0],
                "track_sin": [0.0, 0.0],
                "track_cos": [1.0, 1.0],
                "phase": ["climb", "enroute"],
            }
        )
        world = RealtimeWorld(
            [flight],
            {flight.flight_id: trajectory},
            now=datetime(2026, 9, 7, 10, 0, tzinfo=timezone.utc),
        )
        self.flight_id = flight.flight_id
        app = create_app(world)
        # Windows' Proactor event loop can block while creating the local
        # socket pair used by both TestClient and httpx's ASGI transport.
        # These tests are contract tests, so invoke the registered endpoint
        # functions directly and keep HTTP transport verification in the
        # running-container smoke checks.
        self.endpoints = {route.name: route.endpoint for route in app.routes}

    def test_health(self):
        response = self.endpoints["health"]()
        self.assertEqual(response["status"], "ok")

    def test_flight_response_is_frontend_friendly(self):
        body = self.endpoints["flight"](self.flight_id)
        self.assertIn("current", body)
        self.assertIn("prediction", body)
        self.assertEqual(body["prediction"]["interval_seconds"], 5)
        self.assertTrue(all("timestamp" in p for p in body["prediction"]["points"]))

    def test_missing_flight_is_404(self):
        with self.assertRaises(HTTPException) as raised:
            self.endpoints["flight"]("DOES-NOT-EXIST")
        self.assertEqual(raised.exception.status_code, 404)

    def test_tick_updates_state(self):
        before = self.endpoints["flight"](self.flight_id)["timestamp"]
        response = self.endpoints["tick"](seconds=5)
        self.assertEqual(response["advanced_seconds"], 5)
        after = self.endpoints["flight"](self.flight_id)["timestamp"]
        self.assertNotEqual(before, after)


if __name__ == "__main__":
    unittest.main()
