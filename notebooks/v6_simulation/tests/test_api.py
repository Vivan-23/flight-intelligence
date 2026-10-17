import unittest
from datetime import datetime, timezone

import pandas as pd
from fastapi.testclient import TestClient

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
        self.client = TestClient(create_app(world))

    def test_health(self):
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_flight_response_is_frontend_friendly(self):
        response = self.client.get(f"/api/v1/flights/{self.flight_id}")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("current", body)
        self.assertIn("prediction", body)
        self.assertEqual(body["prediction"]["interval_seconds"], 5)
        self.assertTrue(all("timestamp" in p for p in body["prediction"]["points"]))

    def test_missing_flight_is_404(self):
        response = self.client.get("/api/v1/flights/DOES-NOT-EXIST")
        self.assertEqual(response.status_code, 404)

    def test_tick_updates_state(self):
        before = self.client.get(f"/api/v1/flights/{self.flight_id}").json()["timestamp"]
        response = self.client.post("/api/v1/simulation/tick?seconds=5")
        self.assertEqual(response.status_code, 200)
        after = self.client.get(f"/api/v1/flights/{self.flight_id}").json()["timestamp"]
        self.assertNotEqual(before, after)


if __name__ == "__main__":
    unittest.main()
