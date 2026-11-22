import os
import tempfile
import unittest
from pathlib import Path

from v6_simulation import checkpoint

SIGNATURE = {"version": 2, "week": 2}


def snapshot(tick):
    return {"version": checkpoint.VERSION, "prefix": "rtest", "signature": SIGNATURE,
            "states": {"F1": {}}, "tick": tick}


class TestCheckpointFiles(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "checkpoint.pkl"

    def tearDown(self):
        self.dir.cleanup()

    def test_save_keeps_previous_and_reports_size(self):
        size = checkpoint.save_atomic(self.path, snapshot(1))
        self.assertEqual(size, self.path.stat().st_size)
        checkpoint.save_atomic(self.path, snapshot(2))
        self.assertEqual(checkpoint.load(self.path, SIGNATURE)["tick"], 2)
        self.assertEqual(checkpoint._read(checkpoint.previous_path(self.path))["tick"], 1)

    def test_corrupt_latest_falls_back_to_previous(self):
        checkpoint.save_atomic(self.path, snapshot(1))
        checkpoint.save_atomic(self.path, snapshot(2))
        self.path.write_bytes(b"\x80\x05truncated")
        self.assertEqual(checkpoint.load(self.path, SIGNATURE)["tick"], 1)

    def test_interrupted_save_still_counts_as_existing(self):
        checkpoint.save_atomic(self.path, snapshot(1))
        checkpoint.save_atomic(self.path, snapshot(2))
        # Simulate a crash between "latest -> .prev" and "temp -> latest".
        os.unlink(self.path)
        self.assertTrue(checkpoint.exists(self.path))
        self.assertEqual(checkpoint.load(self.path, SIGNATURE)["tick"], 1)

    def test_signature_mismatch_is_incompatible_and_archived(self):
        checkpoint.save_atomic(self.path, snapshot(1))
        checkpoint.save_atomic(self.path, snapshot(2))
        with self.assertRaises(checkpoint.IncompatibleCheckpoint):
            checkpoint.load(self.path, {"version": 2, "week": 3})
        archived = checkpoint.archive_incompatible(self.path)
        self.assertTrue(archived.exists())
        self.assertFalse(checkpoint.exists(self.path))
        self.assertEqual(len(list(Path(self.dir.name).glob("*.incompatible-*"))), 2)


if __name__ == "__main__":
    unittest.main()


class TestCaptureRestore(unittest.TestCase):
    def test_restored_engine_continues_identically_and_skips_future_flights(self):
        from datetime import timedelta
        from types import SimpleNamespace
        from v5_seed_builder import make_v5_seed
        from v6_simulation.scheduler import build_base_week
        from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
        from tests.test_scheduled_engine import fixed_predictor

        week = build_base_week("2026-09-07")
        first = min(f.actual_departure for f in week)
        flights = sorted(week, key=lambda f: f.actual_departure)[:40]
        seeds = {f.flight_id: make_v5_seed(f, seed=i) for i, f in enumerate(flights)}
        def engine():
            return ScheduledRealtimeEngine(flights, seeds, fixed_predictor, start_time=first)
        # The fixed predictor keeps no model state; give capture an empty V5 view.
        class Predictor(dict):
            def __missing__(self, key):
                value = SimpleNamespace(window=[], timestamp=None, step=0, reached=False,
                                        last_output=None)
                self[key] = value
                return value
        live = engine()
        for _ in range(120):
            live.step()
        snap = checkpoint.capture(live, SimpleNamespace(states=Predictor()), prefix="r", signature=SIGNATURE)
        started = [f for f in flights if f.actual_departure <= live.now]
        self.assertEqual(set(snap["states"]), {f.flight_id for f in started})
        self.assertLess(len(snap["states"]), len(flights))

        resumed = engine()
        checkpoint.restore(resumed, SimpleNamespace(states=Predictor()), snap)
        for _ in range(200):
            self.assertEqual(live.step(), resumed.step())


class TestLandedFlightsAreNotStored(unittest.TestCase):
    def test_completed_flights_are_excluded_and_restore_still_works(self):
        from types import SimpleNamespace
        from v5_seed_builder import make_v5_seed
        from v6_simulation.scheduler import build_base_week
        from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
        from tests.test_scheduled_engine import fixed_predictor

        week = sorted(build_base_week("2026-09-07"), key=lambda f: f.actual_departure)[:30]
        first = min(f.actual_departure for f in week)
        seeds = {f.flight_id: make_v5_seed(f, seed=i) for i, f in enumerate(week)}
        def engine():
            return ScheduledRealtimeEngine(week, seeds, fixed_predictor, start_time=first)
        empty = SimpleNamespace(states={fid: SimpleNamespace(window=[], timestamp=None, step=0, reached=False,
                                                             last_output=None) for fid in seeds})
        live = engine()
        for _ in range(60):
            live.step()
        landed = next(f.flight_id for f in week if f.actual_departure <= live.now)
        live.completed.add(landed)
        snap = checkpoint.capture(live, empty, prefix="r", signature=SIGNATURE)
        self.assertNotIn(landed, snap["states"])
        self.assertIn(landed, snap["completed"])
        resumed = engine()
        checkpoint.restore(resumed, empty, snap)
        self.assertIn(landed, resumed.completed)
        for _ in range(30):
            self.assertEqual(live.step(), resumed.step())
