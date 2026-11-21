
r"""
V6 production runner:
    synthetic V6 world -> V5 30-point seed -> existing V5 multimodel generator.

Place this file at:
    C:\Users\vivan\OneDrive\Desktop\Projects\flight-intelligence\notebooks\v6_simulation\run_v6.py

Examples:
    python run_v6.py
    python run_v6.py --week 2 --flights 5
    python run_v6.py --week 3 --flights 10 --seed 42

IMPORTANT:
The V5 implementation is kept in its existing notebook. This runner loads
the notebook's V5 setup/training/generator cells into this Python process.
That means the first run can be expensive because the V5 specialists are
trained/loaded once. They are then reused for all selected flights in this
run.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from datetime import timedelta

import pandas as pd

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    
THIS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = THIS_DIR.parents[1]

# ---------------------------------------------------------------------------
# Locate the V5 notebook. Override with --v5-notebook if your filename differs.
# ---------------------------------------------------------------------------
DEFAULT_V5_NAMES = [
    "trajectory_generation_v5_multimodel_time_improved.ipynb",
    "trajectory_generation_v5_multimodel_time_improved_v2.ipynb",
    "trajectory_generation_v5_multimodel_realtime.ipynb",
    "trajectory_generation_v5_multimodel.ipynb",
    "trajectory_generation_v5_realtime_live.ipynb",
]

V5_NOTEBOOK_DIR = PROJECT_ROOT / "notebooks"


def find_v5_notebook(explicit: str | None) -> Path:
    if explicit:
        p = Path(explicit).expanduser().resolve()
        if not p.exists():
            raise FileNotFoundError(f"V5 notebook not found: {p}")
        return p

    for name in DEFAULT_V5_NAMES:
        p = V5_NOTEBOOK_DIR / name
        if p.exists():
            return p

    matches = sorted(V5_NOTEBOOK_DIR.glob("trajectory_generation_v5*.ipynb"))
    if matches:
        # Prefer the time-improved notebook if the exact name is different.
        matches.sort(
            key=lambda p: (
                "time" not in p.name.lower(),
                "multimodel" not in p.name.lower(),
                p.name,
            )
        )
        return matches[0]

    raise FileNotFoundError(
        "Could not find a V5 notebook in "
        f"{V5_NOTEBOOK_DIR}. Pass --v5-notebook PATH."
    )


def load_v5_generator(notebook_path: Path, *, include_realtime: bool = False):
    """
    Load the existing V5 notebook without executing its demonstration/test
    cells.

    We execute the notebook code cells only through the cell that defines
    generate_complete_flight_v5_multimodel(). This includes V5's normal
    model/data setup and specialist training/loading, but stops before the
    notebook's single-flight demo and validation cells.
    """
    try:
        import nbformat
    except ImportError as exc:
        raise ImportError(
            "nbformat is required. Install with: "
            "python -m pip install nbformat"
        ) from exc

    nb = nbformat.read(notebook_path, as_version=4)

    namespace = {
    	"__name__": "__v5_runtime__",
    	"__file__": str(notebook_path),
    	"time": time,
	}

    executed = 0
    found_generator = False

    for cell in nb.cells:
        if cell.cell_type != "code":
            continue

        source = cell.source
        lower = source.lower()

        # Stop BEFORE the notebook's actual test/demo calls.
        is_demo = (
            "v5 multimodel single-flight test" in lower
            or "v5 multimodel final validation" in lower
            or "v5 single-flight validation" in lower
        )
        is_realtime_setup = "full real-time / multi-flight generator" in lower
        if is_realtime_setup and not include_realtime:
            break
        if is_demo:
            # Realtime setup lives after the notebook's batch demonstrations.
            # Batch mode stops here; realtime mode skips those executable demos
            # and continues to the stateful realtime API definitions.
            if not include_realtime:
                break
            continue

        # Execute the setup and function definitions.
        exec(compile(source, str(notebook_path), "exec"), namespace, namespace)
        executed += 1

        if "def generate_complete_flight_v5_multimodel" in source and not include_realtime:
            found_generator = True
            break

        if include_realtime and "def run_realtime_multiflight" in source:
            found_generator = True
            break

    if not found_generator:
        expected = (
            "run_realtime_multiflight()"
            if include_realtime
            else "generate_complete_flight_v5_multimodel()"
        )
        raise RuntimeError(
            "The selected V5 notebook did not expose "
            f"{expected} before its test cells."
        )

    generator = namespace["generate_complete_flight_v5_multimodel"]

    print(f"\n✓ V5 notebook loaded: {notebook_path.name}")
    print(f"✓ V5 setup cells executed: {executed}")
    if include_realtime:
        print("✓ Existing V5 realtime API is ready")
    else:
        print("✓ Existing generate_complete_flight_v5_multimodel() is ready")

    return generator, namespace


def run_scheduled_realtime(args, active, make_v5_seed, v5_namespace, catalogue=None, weekly_events=None):
    """Run loaded V5 models under the schedule-aware V6 10-second clock."""
    from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
    from v6_simulation.v5_realtime_adapter import V5RealtimePredictor
    from v6_simulation.backend_publisher import BackendPublisher
    from v6_simulation.rabbitmq_publisher import RabbitMQPublisher
    from v6_simulation.config import AIRPORTS

    state_type = v5_namespace.get("RealTimeFlightState")
    update = v5_namespace.get("realtime_update_flight")
    airport_coordinates = v5_namespace.get("airport_coordinates")
    if not state_type or not update or not airport_coordinates:
        raise RuntimeError("V5 realtime API was not loaded from the notebook.")

    histories = {}
    v5_states = {}
    for index, flight in enumerate(active, 1):
        seed = make_v5_seed(flight, seed=args.seed + index)
        configured = AIRPORTS.get(str(flight.destination).upper())
        if configured is None:
            raise ValueError(f"No configured coordinates for {flight.destination}.")
        destination = (configured.lat, configured.lon)
        histories[flight.flight_id] = seed
        v5_states[flight.flight_id] = state_type(
            flight.flight_id, seed, destination[0], destination[1]
        )

    # TabPFN takes seconds per checkpoint.  If every flight asks for it on the
    # same tick, the shared 10-second world clock stalls.  Give each flight an
    # inexpensive HGB control cache first, then distribute genuine TabPFN
    # refreshes across the long checkpoint interval.  GRU and HGB still run at
    # every 10-second simulation step.
    tabpfn_interval = max(1, int(args.tabpfn_interval))
    # The notebook's shared control helper reads this module-global value.
    # Updating it here is required for realtime_update_flight(), which accepts
    # an interval argument but delegates the checkpoint decision to that helper.
    v5_namespace["TABPFN_INFERENCE_INTERVAL"] = tabpfn_interval
    v5_namespace["REALTIME_TABPFN_INTERVAL"] = tabpfn_interval
    feature_builder = v5_namespace.get("build_current_tabular_features")
    hgb_models = v5_namespace.get("hgb_models")
    control_targets = v5_namespace.get("CONTROL_TARGETS")
    if not feature_builder or not hgb_models or not control_targets:
        raise RuntimeError("V5 control specialists were not loaded from the notebook.")
    warmup_ticks = min(30, max(1, tabpfn_interval - 1))
    state_count = max(1, len(v5_states))
    def stagger_tabpfn_refreshes(only_missing=False):
        for index, state in enumerate(v5_states.values()):
            if only_missing and state.tabpfn_cache["prediction"] is not None:
                # Restored flight: keep its saved refresh schedule so the
                # resumed run follows the same trajectory as an uninterrupted one.
                continue
            if state.tabpfn_cache["prediction"] is None:
                features = feature_builder(
                    state.window[-1], state.destination_lat, state.destination_lon
                )
                state.tabpfn_cache["prediction"] = {
                    target: float(hgb_models[target].predict(features)[0])
                    for target in control_targets
                }
            first_refresh = warmup_ticks + int(
                index * (tabpfn_interval - warmup_ticks) / state_count
            )
            state.tabpfn_cache["last_step"] = (
                state.step + first_refresh - tabpfn_interval
            )

    stagger_tabpfn_refreshes()

    predictor = V5RealtimePredictor(
        v5_states,
        update,
        update_batch=v5_namespace.get("realtime_update_flights_batch"),
        step_seconds=10,
        tabpfn_interval=tabpfn_interval,
    )
    start_time = min(f.actual_departure for f in active)
    engine = ScheduledRealtimeEngine(
        active, histories, predictor, start_time=start_time - timedelta(seconds=10),
        simulation_step_seconds=10,
    )

    resumed = getattr(args, "_resume_checkpoint", None)
    checkpoint_path = getattr(args, "_checkpoint_path", None)
    checkpoint_signature = getattr(args, "_checkpoint_signature", None)
    if resumed:
        from v6_simulation.checkpoint import restore
        restore(engine, predictor, resumed)
        stagger_tabpfn_refreshes(only_missing=True)
        print(f"Restored simulation tick {engine.tick_number} at {engine.now.isoformat()}", flush=True)
    publisher = None
    if args.backend_url:
        publisher = BackendPublisher(args.backend_url)
        print(f"Waiting for backend: {args.backend_url}")
        publisher.wait_until_ready()
        if not resumed:
            publisher.provision(catalogue if catalogue is not None else active)
        else:
            if args.rabbitmq_url:
                drain = RabbitMQPublisher(args.rabbitmq_url)
                try:
                    print("Waiting for queued pre-crash observations to persist...", flush=True)
                    drain.wait_until_drained()
                finally:
                    drain.close()
            result = publisher.trim_observations_after(engine.now, args.run_prefix)
            print(
                f"Removed {result['pointsRemoved']} stale observations and "
                f"{result.get('inboxForgotten', 0)} inbox entries beyond the "
                f"recovery checkpoint.", flush=True
            )
        print(f"Provisioned V6 flight catalogue in the backend.")

    queue_publisher = None
    if args.rabbitmq_url:
        if publisher is None:
            raise RuntimeError("--rabbitmq-url requires --backend-url so flights are provisioned first.")
        queue_publisher = RabbitMQPublisher(args.rabbitmq_url)
        print("RabbitMQ flight-state publisher is ready.")

    control = None
    pending_snapshot = resumed.get("pending_snapshot") if resumed else None
    # Arrivals not yet persisted when the checkpoint was written.
    pending_arrivals = list(resumed.get("pending_arrivals", [])) if resumed else []
    def save_checkpoint():
        if checkpoint_path:
            from v6_simulation.checkpoint import capture, save_atomic
            started = time.perf_counter()
            snapshot = capture(engine, predictor, prefix=args.run_prefix,
                signature=checkpoint_signature, run_id=str(control.run_id) if control else None,
                pending_snapshot=pending_snapshot)
            snapshot["pending_arrivals"] = list(pending_arrivals)
            size = save_atomic(checkpoint_path, snapshot)
            print(f"Checkpoint saved at tick {engine.tick_number}: "
                  f"{size / 1e6:.1f} MB in {time.perf_counter() - started:.2f}s", flush=True)
    if queue_publisher is not None:
        from v6_simulation.control_agent import ControlAgent, RecoveryBlocked
        control = ControlAgent(args.rabbitmq_url, args.backend_url, engine, predictor, publisher, state_type, make_v5_seed, weekly_events, args.run_prefix, run_id=resumed.get("run_id") if resumed else None, checkpoint_callback=save_checkpoint if checkpoint_path else None)
        print(f"Simulation controls ready for run {control.run_id}", flush=True)

    if checkpoint_path and queue_publisher is None:
        raise RuntimeError("Checkpoint recovery requires the durable RabbitMQ publisher")
    if resumed and pending_snapshot:
        queue_publisher.publish_snapshot(pending_snapshot)
        print("Replayed the last saved tick safely", flush=True)
    if checkpoint_path:
        save_checkpoint()
    checkpoint_every = max(
        1, int(os.environ.get("FLIGHT_CHECKPOINT_INTERVAL_TICKS", "60"))
    )
    print("\nV6 SCHEDULED REALTIME RUN")
    print(
        "Wall tick: 1 second | Simulation tick: 10 seconds | "
        f"TabPFN refresh interval: {tabpfn_interval} ticks (staggered)",
        flush=True,
    )
    print("Press Ctrl+C to stop a continuous run.")
    ticks = 0
    try:
        while args.realtime_ticks == 0 or ticks < args.realtime_ticks:
            started = time.perf_counter()
            phase_times = {}
            mark = time.perf_counter()
            if control is not None:
                try: control.poll()
                except RecoveryBlocked: raise
                except Exception as exc: print(f"Simulation controls temporarily unavailable: {exc}", flush=True)
            phase_times["controls"] = time.perf_counter() - mark
            predictor.timing.clear()
            mark = time.perf_counter()
            snapshot = engine.step()
            phase_times["engine_step"] = time.perf_counter() - mark
            pending_snapshot = snapshot
            mark = time.perf_counter()
            # A checkpoint includes every scheduled flight and its V5 window.
            # Serialising thousands of future flights on every 10-second tick
            # stalls the live clock. Save every ten simulated minutes instead;
            # control actions still call save_checkpoint immediately.
            if checkpoint_path and (ticks + 1) % checkpoint_every == 0:
                save_checkpoint()
            phase_times["checkpoint"] = time.perf_counter() - mark
            mark = time.perf_counter()
            if queue_publisher is not None:
                queue_publisher.publish_snapshot(snapshot)
            elif publisher is not None:
                # Keep HTTP state publishing as a local-development fallback
                # when RabbitMQ is intentionally not configured.
                publisher.publish_snapshot(snapshot)
            if publisher is not None:
                for arrival in snapshot.get("arrivals", ()):
                    pending_arrivals.append(arrival)
                still_pending = []
                for arrival in pending_arrivals:
                    try:
                        publisher.mark_arrived(arrival["flight_id"], arrival["arrived_at"])
                    except Exception as exc:
                        # Status is idempotent; retry on a later tick rather
                        # than stalling the world clock on a transient error.
                        still_pending.append(arrival)
                        print(f"Arrival status for {arrival['flight_id']} deferred: {exc}", flush=True)
                pending_arrivals = still_pending
            ticks += 1
            # At current traffic, printing every observation creates more than
            # one hundred Docker log writes per tick and starves the clock.
            # Keep a compact periodic health record instead.
            phase_times["publish"] = time.perf_counter() - mark
            if ticks == 1 or ticks % 30 == 0:
                model = predictor.timing
                model_total = sum(model.get(k, 0.0) for k in ("gru_seconds", "hgb_seconds", "tabpfn_seconds", "physics_seconds"))
                print(
                    f"tick={snapshot['tick']} | {snapshot['timestamp']} | "
                    f"active={snapshot['flight_count']} | "
                    f"work={time.perf_counter() - started:.3f}s | "
                    f"step={phase_times['engine_step']:.3f} "
                    f"(gru={model.get('gru_seconds', 0):.3f} hgb={model.get('hgb_seconds', 0):.3f} "
                    f"tabpfn={model.get('tabpfn_seconds', 0):.3f}x{int(model.get('tabpfn_checkpoints', 0))} "
                    f"physics={model.get('physics_seconds', 0):.3f} "
                    f"overhead={phase_times['engine_step'] - model_total:.3f}) "
                    f"publish={phase_times['publish']:.3f} controls={phase_times['controls']:.3f} "
                    f"checkpoint={phase_times['checkpoint']:.3f}",
                    flush=True,
                )
            remaining = args.wall_tick_seconds - (time.perf_counter() - started)
            if remaining > 0:
                time.sleep(remaining)
    except KeyboardInterrupt:
        print("Realtime run stopped.")
    finally:
        if control is not None:
            control.close()
        if queue_publisher is not None:
            queue_publisher.close()

    return {"ticks": ticks, "last_timestamp": engine.now.isoformat()}


def import_v6():
    if str(THIS_DIR) not in sys.path:
        sys.path.insert(0, str(THIS_DIR))

    from v6_simulation.simulation import build_seven_weeks
    from v6_simulation.validator import validate_schedule
    from v5_seed_builder import make_v5_seed
    return build_seven_weeks, validate_schedule, make_v5_seed


def run(args):
    build_seven_weeks, validate_schedule, make_v5_seed = import_v6()

    from v6_simulation.config import V6Config

    # 1. Build the synthetic aviation world.
    sim = build_seven_weeks(
        start_date=args.start_date,
        seed=args.seed,
        config=V6Config(seed=args.seed, traffic_multiplier=args.traffic_multiplier),
    )

    week_index = args.week - 1
    if week_index < 0 or week_index >= len(sim["weeks"]):
        raise ValueError("--week must be between 1 and 7")

    from v6_simulation.checkpoint import exists as checkpoint_exists
    checkpoint_path = os.environ.get("FLIGHT_CHECKPOINT_PATH") if args.realtime_ticks is not None else None
    signature = {"version": 2, "motion_model": "v5-residual-glide-3", "week": args.week, "start_date": args.start_date,
                 "seed": args.seed, "traffic_multiplier": args.traffic_multiplier,
                 "flights": args.flights, "notebook": args.v5_notebook,
                 "tabpfn_interval": args.tabpfn_interval}
    resumed = None
    if checkpoint_path and os.environ.get("FLIGHT_CHECKPOINT_REQUIRED") == "1" and not checkpoint_exists(checkpoint_path):
        raise RuntimeError("Required recovery checkpoint is missing; refusing to start a fresh run")
    if checkpoint_path and checkpoint_exists(checkpoint_path):
        from v6_simulation.checkpoint import IncompatibleCheckpoint, archive_incompatible, load
        try:
            resumed=load(checkpoint_path,signature)
        except IncompatibleCheckpoint:
            if os.environ.get("FLIGHT_CHECKPOINT_REQUIRED") == "1":
                raise
            # Raising here would put restart: on-failure into a crash loop.
            # Keep the old file for inspection and start a new run instead.
            archived = archive_incompatible(checkpoint_path)
            print(f"Checkpoint is incompatible with this configuration; archived to {archived} and starting a new run.", flush=True)
            resumed=None
    if resumed is not None:
        if not resumed.get("run_id"): raise RuntimeError("Checkpoint has no control run ID")
        args.run_prefix=resumed["prefix"]
    args._checkpoint_path=checkpoint_path
    args._checkpoint_signature=signature
    args._resume_checkpoint=resumed
    flights = sim["weeks"][week_index]
    if args.run_prefix.upper() == "AUTO":
        import uuid
        args.run_prefix = "r" + uuid.uuid4().hex[:10]
    # Give a deliberately new run distinct IDs so historical snapshots cannot
    # overwrite its timestamps or mix with the previous schedule.
    if args.run_prefix:
        import re
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,12}", args.run_prefix):
            raise ValueError("--run-prefix must be 1-12 letters, digits, _ or -")
        for flight in flights:
            flight.flight_id = f"{args.run_prefix}-{flight.flight_id}"
            flight.base_flight_id = f"{args.run_prefix}-{flight.base_flight_id}"
            if len(flight.flight_id) > 50 or len(flight.base_flight_id) > 50:
                raise ValueError("Namespaced flight ID exceeds backend limit")
    weekly_events = [dict(event) for event in sim["events"][week_index]]
    if args.run_prefix:
        for event in weekly_events:
            if event.get("flight_id"):
                event["flight_id"] = f"{args.run_prefix}-{event['flight_id']}"
    if resumed:
        flights=resumed["flights"]
    report = sim["reports"][week_index]

    print("\n" + "=" * 72)
    print("V6 → V5 END-TO-END RUN")
    print("=" * 72)
    print(f"Week                 : {args.week}")
    print(f"V6 flights            : {len(flights)}")
    print(f"Cancelled             : {report.stats['cancelled']}")

    active = list(flights) if resumed else [f for f in flights if f.status != "CANCELLED"]

    if args.flights is not None and not resumed:
        # The catalog is grouped by route, so taking its first N rows can
        # select departures hours apart.  A realtime dashboard needs a
        # genuine departure wave: preserve each flight's schedule, but choose
        # the earliest scheduled cohort so several aircraft become airborne
        # together instead of leaving the screen idle for hours.
        active = sorted(
            active,
            key=lambda flight: (flight.actual_departure, flight.flight_id),
        )[: args.flights]

    print(f"Flights sent to V5    : {len(active)}")

    if not active:
        raise RuntimeError("No active flights available for V5.")
    import time
   
    # 2. Load the actual V5 once.
    v5_notebook = find_v5_notebook(args.v5_notebook)
    load_start = time.perf_counter()
    v5_generator, v5_namespace = load_v5_generator(
        v5_notebook, include_realtime=args.realtime_ticks is not None
    )
    v5_namespace["time"] = time
    load_seconds = time.perf_counter() - load_start

    print(f"V5 setup/load time     : {load_seconds:.2f} s")

    if args.realtime_ticks is not None:
        return run_scheduled_realtime(
            args, active, make_v5_seed, v5_namespace, catalogue=flights, weekly_events=weekly_events
        )

    # 3. Generate trajectories.
    output_dir = THIS_DIR / "outputs" / f"v6_week_{args.week:02d}"
    output_dir.mkdir(parents=True, exist_ok=True)

    run_summary = {
        "week": args.week,
        "seed": args.seed,
        "v5_notebook": str(v5_notebook),
        "requested_flights": args.flights,
        "v6_flights": len(flights),
        "cancelled": report.stats["cancelled"],
        "v5_attempted": len(active),
        "v5_success": 0,
        "v5_failed": 0,
        "flights": [],
    }

    total_start = time.perf_counter()

    for i, flight in enumerate(active, 1):
        flight_start = time.perf_counter()

        print(
            f"\n[{i}/{len(active)}] "
            f"{flight.flight_id}: "
            f"{flight.origin} → {flight.destination} "
            f"{flight.status}"
        )

        try:
            seed_df = make_v5_seed(
                flight,
                seed=args.seed + i,
            )

            if len(seed_df) != 30:
                raise ValueError(
                    f"V5 seed has {len(seed_df)} rows; expected exactly 30."
                )

            # V5's notebook uses airportsdata internally for coordinates.
            # Reuse that already-loaded database when available.
            airports = v5_namespace.get("airports")
            if airports is not None:
                origin = flight.origin
                destination = flight.destination

                if origin in airports and destination in airports:
                    # Seed builder remains authoritative for seed construction.
                    pass

            destination = str(flight.destination).upper()
            airport_coordinates = v5_namespace.get("airport_coordinates")

            if airport_coordinates is None:
                raise RuntimeError(
                    "V5 notebook did not expose airport_coordinates()."
                )

            destination_coord = airport_coordinates(destination)
            if destination_coord is None:
                raise ValueError(
                    f"No V5 airport coordinates for {destination}."
                )

            trajectory, reached = v5_generator(
                seed_df,
                destination_coord[0],
                destination_coord[1],
                max_steps=args.max_steps,
                tabpfn_interval=args.tabpfn_interval,
            )

            elapsed = time.perf_counter() - flight_start

            if trajectory is None or len(trajectory) == 0:
                raise RuntimeError("V5 returned an empty trajectory.")

            # Per-flight artifact.
            trajectory_path = (
                output_dir / f"{flight.flight_id}_trajectory.csv"
            )
            trajectory.to_csv(trajectory_path, index=False)

            # Seed is useful for reproducibility/debugging.
            seed_path = output_dir / f"{flight.flight_id}_seed.csv"
            seed_df.to_csv(seed_path, index=False)

            run_summary["v5_success"] += 1
            run_summary["flights"].append(
                {
                    "flight_id": flight.flight_id,
                    "origin": flight.origin,
                    "destination": flight.destination,
                    "status": flight.status,
                    "delay_minutes": flight.delay_minutes,
                    "points": int(len(trajectory)),
                    "reached_destination": bool(reached),
                    "elapsed_seconds": round(elapsed, 3),
                    "trajectory_file": trajectory_path.name,
                    "seed_file": seed_path.name,
                }
            )

            print(
                f"  ✓ {len(trajectory)} points | "
                f"reached={reached} | {elapsed:.2f}s"
            )

        except Exception as exc:
            elapsed = time.perf_counter() - flight_start
            run_summary["v5_failed"] += 1
            run_summary["flights"].append(
                {
                    "flight_id": flight.flight_id,
                    "origin": flight.origin,
                    "destination": flight.destination,
                    "status": flight.status,
                    "delay_minutes": flight.delay_minutes,
                    "error": f"{type(exc).__name__}: {exc}",
                    "elapsed_seconds": round(elapsed, 3),
                }
            )
            print(f"  ✗ FAILED after {elapsed:.2f}s: {exc}")

    run_summary["total_v5_seconds"] = round(
        time.perf_counter() - total_start, 3
    )

    # 4. Save one machine-readable run summary.
    summary_path = output_dir / "run_summary.json"
    summary_path.write_text(
        json.dumps(run_summary, indent=2),
        encoding="utf-8",
    )

    print("\n" + "=" * 72)
    print("V6 → V5 RESULT")
    print("=" * 72)
    print(f"V5 success             : {run_summary['v5_success']}")
    print(f"V5 failed              : {run_summary['v5_failed']}")
    print(f"Trajectory time        : {run_summary['total_v5_seconds']:.2f}s")
    print(f"Output directory       : {output_dir}")
    print(f"Summary                : {summary_path}")

    if run_summary["v5_failed"]:
        print("\nFailed flights:")
        for item in run_summary["flights"]:
            if "error" in item:
                print(f"  - {item['flight_id']}: {item['error']}")

    return run_summary


def parse_args():
    parser = argparse.ArgumentParser(
        description="Run V6 synthetic flights through the existing V5 generator."
    )
    parser.add_argument("--traffic-multiplier", type=int, default=1, choices=range(1, 9),
                        help="Multiply route frequency (4 targets ~51 concurrently airborne during active hours).")
    parser.add_argument("--run-prefix", default="", help="Unique prefix for flight IDs in this simulation run.")
    parser.add_argument(
        "--week",
        type=int,
        default=2,
        help="V6 week to simulate (1-7). Default: 2",
    )
    parser.add_argument(
        "--backend-url",
        default=os.environ.get("BACKEND_URL"),
        help="Optional .NET API base URL. Inside Docker use http://api:8080.",
    )
    parser.add_argument(
        "--rabbitmq-url",
        default=os.environ.get("RABBITMQ_URL"),
        help="RabbitMQ AMQP URL for durable flight-state events.",
    )
    parser.add_argument(
        "--flights",
        type=int,
        default=None,
        help="Optional cap on flights sent to V5. Omit to simulate the full selected week.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Simulation seed. Default: 42",
    )
    parser.add_argument(
        "--start-date",
        default="2026-09-07",
        help="Base-week Monday. Default: 2026-09-07",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=3000,
        help="Maximum V5 trajectory steps.",
    )
    parser.add_argument(
        "--tabpfn-interval",
        type=int,
        default=75,
        help="V5 TabPFN checkpoint interval.",
    )
    parser.add_argument(
        "--v5-notebook",
        default=None,
        help="Explicit path to the working V5 notebook.",
    )
    parser.add_argument(
        "--realtime-ticks",
        type=int,
        default=None,
        help="Run V5 under V6's 10-second scheduled world clock. Use 0 to run continuously.",
    )
    parser.add_argument(
        "--wall-tick-seconds",
        type=float,
        default=1.0,
        help="Real seconds between realtime ticks. Default: 1.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run(args)
