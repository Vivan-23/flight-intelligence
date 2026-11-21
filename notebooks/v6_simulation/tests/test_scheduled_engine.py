from dataclasses import replace
from datetime import timedelta
import unittest

import pandas as pd

from v5_seed_builder import make_v5_seed
from v6_simulation.scheduler import build_base_week
from v6_simulation.scheduled_engine import ScheduledRealtimeEngine


def fixed_predictor(history, _destination_lat, _destination_lon):
    last = history.iloc[-1].copy()
    last["timestamp_utc"] = pd.to_datetime(last["timestamp_utc"], utc=True) + pd.Timedelta(seconds=10)
    last["latitude"] = float(last["latitude"]) + 0.001
    return pd.DataFrame([last])


def v5_like_predictor(history, _destination_lat, _destination_lon):
    """Mimic V5 output, which omits seed-only identity columns."""
    last = fixed_predictor(history, _destination_lat, _destination_lon).iloc[0]
    return pd.DataFrame([last.drop(labels=["trajectory_id", "destination_icao"])])


class TestScheduledRealtimeEngine(unittest.TestCase):
    def test_completed_predictor_does_not_stop_world_clock(self):
        from v6_simulation.v5_realtime_adapter import FlightCompleted
        flight = build_base_week("2026-09-07")[0]
        seed = make_v5_seed(flight, seed=42)
        def completed(*args):
            raise FlightCompleted(flight.flight_id)
        engine = ScheduledRealtimeEngine(
            [flight], {flight.flight_id: seed}, completed,
            start_time=flight.actual_departure,
        )
        for _ in range(29):
            engine.step()
        completion = engine.step()
        self.assertEqual(completion["flight_count"], 0)
        # Physical capture is reported once, at the last emitted observation.
        self.assertEqual(
            [a["flight_id"] for a in completion["arrivals"]], [flight.flight_id]
        )
        self.assertEqual(
            pd.Timestamp(completion["arrivals"][0]["arrived_at"]),
            pd.Timestamp(seed.iloc[-1]["timestamp_utc"]),
        )
        later = engine.step()
        self.assertEqual(later["flight_count"], 0)
        self.assertEqual(later["arrivals"], [])
        self.assertIn(flight.flight_id, engine.completed)

    def test_emits_one_active_flight_observation_per_ten_second_tick(self):
        flight = build_base_week("2026-09-07")[0]
        seed = make_v5_seed(flight, seed=42)
        engine = ScheduledRealtimeEngine(
            [flight], {flight.flight_id: seed}, fixed_predictor,
            start_time=flight.actual_departure,
        )

        snapshots = [engine.step() for _ in range(31)]
        self.assertTrue(all(item["flight_count"] == 1 for item in snapshots))
        times = [pd.Timestamp(item["flights"][0]["timestamp"]) for item in snapshots]
        self.assertEqual(
            [int((b - a).total_seconds()) for a, b in zip(times, times[1:])],
            [10] * 30,
        )
        # Ticks 1..29 are seed points; ticks 30 and 31 are V5 predictions.
        self.assertAlmostEqual(
            snapshots[-1]["flights"][0]["state"]["latitude"],
            float(seed.iloc[-1]["latitude"]) + 0.002,
        )

    def test_does_not_emit_before_actual_departure(self):
        flight = build_base_week("2026-09-07")[0]
        seed = make_v5_seed(flight, seed=42)
        engine = ScheduledRealtimeEngine(
            [flight], {flight.flight_id: seed}, fixed_predictor,
            start_time=flight.actual_departure - timedelta(seconds=20),
        )
        self.assertEqual(engine.step()["flight_count"], 0)
        self.assertEqual(engine.step()["flight_count"], 1)

    def test_keeps_a_late_flight_airborne_until_v5_confirms_landing(self):
        """A timetable must not make an aircraft disappear mid-flight."""
        original = build_base_week("2026-09-07")[0]
        flight = replace(
            original,
            actual_arrival=original.actual_departure + timedelta(seconds=20),
        )
        seed = make_v5_seed(flight, seed=42)
        engine = ScheduledRealtimeEngine(
            [flight], {flight.flight_id: seed}, fixed_predictor,
            start_time=flight.actual_departure,
        )

        engine.step()  # 10 seconds: still on timetable.
        late_snapshot = engine.step()  # 20 seconds: timetable reached.

        self.assertEqual(late_snapshot["flight_count"], 1)
        self.assertEqual(late_snapshot["flights"][0]["status"], "DELAYED")
        self.assertNotIn(flight.flight_id, engine.completed)

    def test_preserves_identity_between_recursive_v5_steps(self):
        flight = build_base_week("2026-09-07")[0]
        seed = make_v5_seed(flight, seed=42)
        engine = ScheduledRealtimeEngine(
            [flight], {flight.flight_id: seed}, v5_like_predictor,
            start_time=flight.actual_departure,
        )

        # Ticks 30 and 31 invoke V5. The second invocation must still be
        # associated with the same V5 RealTimeFlightState.
        snapshots = [engine.step() for _ in range(31)]
        self.assertEqual(snapshots[-1]["flight_count"], 1)
        self.assertEqual(
            engine.states[flight.flight_id].history.iloc[-1]["trajectory_id"],
            flight.flight_id,
        )


if __name__ == "__main__":
    unittest.main()


class BatchedFixedPredictor:
    """Same motion as fixed_predictor, exposed through the batched interface."""
    def __init__(self, engine_ref):
        self.engine_ref = engine_ref
        self.batches = []

    def __call__(self, history, lat, lon):
        return fixed_predictor(history, lat, lon)

    def step_batch(self, flight_ids):
        self.batches.append(list(flight_ids))
        results = {}
        for fid in flight_ids:
            state = self.engine_ref[0].states[fid]
            history = state.materialize()
            row = fixed_predictor(history, 0, 0).iloc[0].to_dict()
            row["dt_sec"] = 10.0
            results[fid] = row
        return results


class TestBatchedEngine(unittest.TestCase):
    def test_batched_path_matches_per_flight_path(self):
        week = build_base_week("2026-09-07")
        first = min(f.actual_departure for f in week)
        flights = sorted(
            (f for f in week if f.actual_departure < first + timedelta(minutes=20)),
            key=lambda f: f.actual_departure,
        )[:6]
        self.assertGreater(len(flights), 1)
        start = first
        seeds = {f.flight_id: make_v5_seed(f, seed=i) for i, f in enumerate(flights)}
        plain = ScheduledRealtimeEngine(flights, seeds, fixed_predictor, start_time=start)
        ref = [None]
        batched_predictor = BatchedFixedPredictor(ref)
        batched = ScheduledRealtimeEngine(flights, seeds, batched_predictor, start_time=start)
        ref[0] = batched
        for _ in range(240):
            a, b = plain.step(), batched.step()
            self.assertEqual(a, b)
        self.assertTrue(any(len(batch) > 1 for batch in batched_predictor.batches))
        # Lazily merged history equals the per-flight rolling history.
        for fid in plain.states:
            pa = plain.states[fid].history
            pb = batched.states[fid].materialize()
            self.assertEqual(len(pa), len(pb))
            self.assertEqual(list(pa["timestamp_utc"]), list(pb["timestamp_utc"]))
