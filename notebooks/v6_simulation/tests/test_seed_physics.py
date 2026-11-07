import unittest
from v5_seed_builder import make_v5_seed, _haversine_km
from v6_simulation.scheduler import build_base_week

class SeedPhysicsTests(unittest.TestCase):
    def test_seed_positions_and_altitude_follow_reported_speeds(self):
        flight=build_base_week("2026-12-07")[0]
        seed=make_v5_seed(flight,seed=42)
        self.assertEqual(len(seed),30)
        self.assertEqual(seed.iloc[0].timestamp_utc,flight.actual_departure)
        for i in range(1,len(seed)):
            prev,cur=seed.iloc[i-1],seed.iloc[i]
            seconds=(cur.timestamp_utc-prev.timestamp_utc).total_seconds()
            self.assertEqual(seconds,10)
            km=_haversine_km(prev.latitude,prev.longitude,cur.latitude,cur.longitude)
            expected=(prev.ground_speed_kt+cur.ground_speed_kt)/2*1.852*seconds/3600
            self.assertAlmostEqual(km,expected,places=6)
            altitude=(prev.vertical_rate_fpm+cur.vertical_rate_fpm)/2*seconds/60
            self.assertAlmostEqual(cur.altitude_ft-prev.altitude_ft,altitude,places=6)
            self.assertAlmostEqual((cur.ground_speed_kt-prev.ground_speed_kt)/seconds,cur.acceleration_kt_per_sec,places=6)
