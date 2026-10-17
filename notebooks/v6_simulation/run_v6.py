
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
import sys
import time
from pathlib import Path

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


def load_v5_generator(notebook_path: Path):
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
            or "v5 single-flight validation" in lower
            or "full real-time / multi-flight generator" in lower
        )
        if is_demo:
            break

        # Execute the setup and function definitions.
        exec(compile(source, str(notebook_path), "exec"), namespace, namespace)
        executed += 1

        if "def generate_complete_flight_v5_multimodel" in source:
            found_generator = True
            break

    if not found_generator:
        raise RuntimeError(
            "The selected V5 notebook did not expose "
            "generate_complete_flight_v5_multimodel() before its test cells."
        )

    generator = namespace["generate_complete_flight_v5_multimodel"]

    print(f"\n✓ V5 notebook loaded: {notebook_path.name}")
    print(f"✓ V5 setup cells executed: {executed}")
    print("✓ Existing generate_complete_flight_v5_multimodel() is ready")

    return generator, namespace


def import_v6():
    if str(THIS_DIR) not in sys.path:
        sys.path.insert(0, str(THIS_DIR))

    from v6_simulation.simulation import build_seven_weeks
    from v6_simulation.validator import validate_schedule
    from v5_seed_builder import make_v5_seed
    return build_seven_weeks, validate_schedule, make_v5_seed


def run(args):
    build_seven_weeks, validate_schedule, make_v5_seed = import_v6()

    # 1. Build the synthetic aviation world.
    sim = build_seven_weeks(
        start_date=args.start_date,
        seed=args.seed,
    )

    week_index = args.week - 1
    if week_index < 0 or week_index >= len(sim["weeks"]):
        raise ValueError("--week must be between 1 and 7")

    flights = sim["weeks"][week_index]
    report = sim["reports"][week_index]

    print("\n" + "=" * 72)
    print("V6 → V5 END-TO-END RUN")
    print("=" * 72)
    print(f"Week                 : {args.week}")
    print(f"V6 flights            : {len(flights)}")
    print(f"Cancelled             : {report.stats['cancelled']}")

    active = [f for f in flights if f.status != "CANCELLED"]

    if args.flights is not None:
        active = active[: args.flights]

    print(f"Flights sent to V5    : {len(active)}")

    if not active:
        raise RuntimeError("No active flights available for V5.")
    import time
   
    # 2. Load the actual V5 once.
    v5_notebook = find_v5_notebook(args.v5_notebook)
    load_start = time.perf_counter()
    v5_generator, v5_namespace = load_v5_generator(v5_notebook)
    v5_namespace["time"] = time
    load_seconds = time.perf_counter() - load_start

    print(f"V5 setup/load time     : {load_seconds:.2f} s")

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
    parser.add_argument(
        "--week",
        type=int,
        default=2,
        help="V6 week to simulate (1-7). Default: 2",
    )
    parser.add_argument(
        "--flights",
        type=int,
        default=5,
        help="Number of active flights to send to V5. Default: 5",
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
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run(args)
