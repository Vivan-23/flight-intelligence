"""Measure world-engine bookkeeping cost on a full schedule, without ML models.

Builds the real week (traffic x6 by default), drives the scheduled engine with
a trivial batched predictor, and reports per-tick cost against airborne count.
Usage: python scripts/bench/engine_overhead.py [--ticks 1500] [--start-tick 0] [--profile]
"""
import argparse
import cProfile
import pstats
import statistics
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "notebooks/v6_simulation"))
from datetime import timedelta  # noqa: E402
from v5_seed_builder import make_v5_seed  # noqa: E402
from v6_simulation.config import V6Config  # noqa: E402
from v6_simulation.scheduled_engine import ScheduledRealtimeEngine  # noqa: E402
from v6_simulation.simulation import build_seven_weeks  # noqa: E402


class StraightLinePredictor:
    """Advances each flight one step; cost is negligible next to the engine."""
    def __init__(self):
        self.engine = None

    def __call__(self, history, lat, lon):
        raise RuntimeError("batched path expected")

    def step_batch(self, flight_ids):
        out = {}
        for fid in flight_ids:
            state = self.engine.states[fid]
            # Land at the planned arrival so airborne counts match the schedule.
            if state.now + timedelta(seconds=10) >= self.engine.flights[fid].actual_arrival:
                out[fid] = None
                continue
            last = state.pending_rows[-1] if state.pending_rows else state.history.iloc[-1].to_dict()
            row = dict(last)
            row["timestamp_utc"] = pd.Timestamp(state.now) + pd.Timedelta(seconds=10)
            row["latitude"] = float(row["latitude"]) + 0.001
            row["dt_sec"] = 10.0
            out[fid] = row
        return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--ticks", type=int, default=1500)
    p.add_argument("--warm-ticks", type=int, default=2400, help="ticks to skip before measuring (traffic build-up)")
    p.add_argument("--traffic", type=int, default=6)
    p.add_argument("--profile", action="store_true")
    args = p.parse_args()

    sim = build_seven_weeks(start_date="2026-12-07", seed=42,
                            config=V6Config(seed=42, traffic_multiplier=args.traffic))
    flights = [f for f in sim["weeks"][1] if f.status != "CANCELLED"]
    t = time.perf_counter()
    seeds = {f.flight_id: make_v5_seed(f, seed=i) for i, f in enumerate(flights, 1)}
    print(f"{len(flights)} flights, seeds built in {time.perf_counter() - t:.1f}s", flush=True)
    predictor = StraightLinePredictor()
    start = min(f.actual_departure for f in flights) - timedelta(seconds=10)
    engine = ScheduledRealtimeEngine(flights, seeds, predictor, start_time=start)
    predictor.engine = engine

    for _ in range(args.warm_ticks):
        engine.step()
    samples = []
    profiler = cProfile.Profile() if args.profile else None
    if profiler:
        profiler.enable()
    for _ in range(args.ticks):
        t = time.perf_counter()
        snap = engine.step()
        samples.append((snap["flight_count"], time.perf_counter() - t))
    if profiler:
        profiler.disable()
        pstats.Stats(profiler).sort_stats("cumulative").print_stats(18)
    counts = [c for c, _ in samples]
    times = sorted(s for _, s in samples)
    print(f"airborne min/median/max = {min(counts)}/{statistics.median(counts)}/{max(counts)}")
    print(f"engine tick p50={statistics.median(times)*1000:.1f} ms p95={times[int(.95*len(times))]*1000:.1f} ms "
          f"max={times[-1]*1000:.1f} ms")


if __name__ == "__main__":
    main()
