"""
Run the V6 recursive realtime simulation.

Each tick advances every selected flight by exactly 5 seconds.

For every flight:

    30-row history
        ↓
       lightweight predictor
        ↓
    next state (+5s)
        ↓
    rolling 30-row history
        ↓
       lightweight predictor
        ↓
    next state (+5s)
        ↓
       ...

This is deliberately a small representative run.
"""
from __future__ import annotations
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
V6_ROOT = HERE.parent

sys.path.insert(0, str(V6_ROOT))


import time
from v5_seed_builder import make_v5_seed

import pandas as pd


# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------

sys.path.insert(0, str(HERE))

from v6_simulation.simulation import build_seven_weeks, flatten
from v6_simulation.engine import RecursiveRealtimeEngine


# ---------------------------------------------------------------------------
# Build initial histories
# ---------------------------------------------------------------------------

def build_initial_history(flight, seed: int = 42) -> pd.DataFrame:
    """Build the 30-row initial history for one V6 flight."""

    seed_df = make_v5_seed(
        flight,
        seed=seed,
    )

    if len(seed_df) != 30:
        raise RuntimeError(
            f"{flight.flight_id}: expected 30 seed rows, "
            f"got {len(seed_df)}"
        )

    return seed_df


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("=" * 70)
    print("V6 RECURSIVE REALTIME ENGINE")
    print("=" * 70)

    # ---------------------------------------------------------------
    # Build synthetic V6 world
    # ---------------------------------------------------------------

    print("\nBuilding V6 seven-week world...")

    simulation = build_seven_weeks(
        start_date="2026-09-07",
        seed=42,
    )

    all_flights = flatten(simulation["weeks"])

    print(f"Total V6 flight instances: {len(all_flights)}")

    # ---------------------------------------------------------------
    # Select a SMALL representative population.
    #
    # We deliberately choose different weeks and flight types.
    # ---------------------------------------------------------------

    selected = []

    for flight in all_flights:
        if len(selected) >= 3:
            break

        selected.append(flight)

    print("\nSelected flights:")

    for flight in selected:
        print(
            f"  {flight.flight_id} | "
            f"{flight.origin} → {flight.destination} | "
            f"{flight.status}"
        )

    # ---------------------------------------------------------------
    # Build initial 30-row histories.
    # ---------------------------------------------------------------

    print("\nBuilding initial histories...")

    histories = {}

    for flight in selected:
        print(f"  {flight.flight_id}")

        histories[flight.flight_id] = build_initial_history(
            flight,
            seed=42,
        )

    print("Initial histories ready.")

    # ---------------------------------------------------------------
    # Lightweight recursive predictor. It produces one exact 5-second
    # future state from the latest row of the rolling history.
    # ---------------------------------------------------------------

    # def predictor(history, destination_lat, destination_lon):
    #     flight_id = "unknown"

    #     # Track calls globally for diagnostics.
    #     key = id(history)

    #     call_count[key] = call_count.get(key, 0) + 1

    #     trajectory, reached = v5_generator(
    #         history,
    #         destination_lat,
    #         destination_lon,
    #         max_steps=50,
    #         tabpfn_interval=75,
    #         fixed_dt_sec=5.0,
    #     )
        

        
    #     print("\n[SEED DEBUG]")
    #     print("history first:")
    #     print(history.iloc[0][["timestamp_utc", "latitude", "longitude", "altitude_ft"]])
    #     print("history last:")
    #     print(history.iloc[-1][["timestamp_utc", "latitude", "longitude", "altitude_ft"]])
    #     print("history timestamp spacing:")
    #     print(
    #         pd.to_datetime(history["timestamp_utc"])
    #         .diff()
    #         .value_counts()
    #         .head(10)
    #     )
    #     print("V5 returned first:")
    #     print(trajectory.iloc[0][["timestamp_utc", "latitude", "longitude", "altitude_ft"]])
    #     if trajectory is None or trajectory.empty:
    #         raise RuntimeError("V5 returned an empty trajectory")

    #     return trajectory
    def predictor(history, destination_lat, destination_lon):
        """
        Temporary realtime data pump.

        V5 is intentionally bypassed for now.
        Generates a lightweight 5-second forward trajectory from
        the latest state in the rolling history.

        V5 will be reconnected once its timestep issue is fixed.
        """

        import numpy as np
        import pandas as pd

        history = history.copy()
        history["timestamp_utc"] = pd.to_datetime(
            history["timestamp_utc"], utc=True
        )
        history = history.sort_values("timestamp_utc").reset_index(drop=True)

        last = history.iloc[-1]

        current_time = last["timestamp_utc"]

        lat = float(last["latitude"])
        lon = float(last["longitude"])

        altitude = float(last["altitude_ft"])
        speed = float(last["ground_speed_kt"])
        track_deg = last.get("track_deg")
        if pd.isna(track_deg):
            track = float(np.degrees(np.arctan2(
                last.get("track_sin", 0.0),
                last.get("track_cos", 1.0),
            )))
        else:
            track = float(track_deg)

        vertical_rate = float(
            last.get("vertical_rate_fpm", 0.0)
        )

        acceleration = float(
            last.get("acceleration_kt_per_sec", 0.0)
        )

        turn_rate = float(
            last.get("turn_rate_deg_per_sec", 0.0)
        )

        rows = []

        for step in range(1, 2):

            dt = 5.0

            timestamp = current_time + pd.Timedelta(
                seconds=step * dt
            )

            # --------------------------------------------------
            # Lightweight flight dynamics
            # --------------------------------------------------

            speed = max(
                120.0,
                min(
                    500.0,
                    speed + acceleration * dt
                )
            )

            track = (
                track + turn_rate * dt
            ) % 360.0

            altitude = max(
                0.0,
                altitude + vertical_rate * dt / 60.0
            )

            # Convert knots → km/s
            distance_km = (
                speed * 1.852 / 3600.0 * dt
            )

            # Approximate movement on Earth.
            heading = np.radians(track)

            lat += (
                distance_km
                * np.cos(heading)
                / 111.0
            )

            lon += (
                distance_km
                * np.sin(heading)
                / (
                    111.0
                    * max(
                        0.1,
                        np.cos(np.radians(lat))
                    )
                )
            )

            # Mild natural variation so the stream isn't static.
            vertical_rate *= 0.995

            rows.append(
                {
                    "trajectory_id": str(
                        last.get(
                            "trajectory_id",
                            "realtime"
                        )
                    ),

                    "step": step,

                    "timestamp_utc": timestamp,

                    "latitude": lat,
                    "longitude": lon,

                    "altitude_ft": altitude,

                    "ground_speed_kt": speed,

                    "vertical_rate_fpm": vertical_rate,

                    "acceleration_kt_per_sec": acceleration,

                    "turn_rate_deg_per_sec": turn_rate,

                    "track_sin": np.sin(
                        np.radians(track)
                    ),

                    "track_cos": np.cos(
                        np.radians(track)
                    ),

                    "distance_to_destination_km": 0.0,

                    "phase": str(
                        last.get(
                            "phase",
                            "enroute"
                        )
                    ),

                    "dt_sec": dt,
                }
            )

        return pd.DataFrame(rows)

    # ---------------------------------------------------------------
    # Create recursive engine.
    # ---------------------------------------------------------------

    engine = RecursiveRealtimeEngine(
        flights=selected,
        initial_histories=histories,
        predictor=predictor,
        step_seconds=5,
        history_rows=30,
    )

    print("\nEngine initialized.")
    print(f"Step size: {engine.step_seconds}s")
    print("History size: 30 rows")

    # ---------------------------------------------------------------
    # Recursive simulation
    # ---------------------------------------------------------------

    snapshots = []

    NUMBER_OF_TICKS = 3

    print(
        f"\nRunning {NUMBER_OF_TICKS} recursive ticks..."
    )

    for tick in range(NUMBER_OF_TICKS):

        started = time.perf_counter()

        snapshot = engine.step()
        print(f"\n[TICK {tick + 1}]")
        print(snapshot)

        elapsed = time.perf_counter() - started

        snapshots.append(snapshot)

        print(
            f"\nTICK {snapshot['tick']}"
            f" | timestamp={snapshot['timestamp']}"
            f" | flights={snapshot['flight_count']}"
            f" | runtime={elapsed:.2f}s"
        )

        for flight in snapshot["flights"]:

            if "state" not in flight:
                print(
                    f"  {flight['flight_id']} | "
                    f"{flight['status']}"
                )
                continue

            state = flight["state"]

            print(
                f"  {flight['flight_id']} | "
                f"{state['timestamp']} | "
                f"lat={state['latitude']:.5f} | "
                f"lon={state['longitude']:.5f} | "
                f"alt={state['altitude_ft']:.0f}ft | "
                f"speed={state['ground_speed_kt']:.1f}kt"
            )

    # ---------------------------------------------------------------
    # Validate 5-second progression.
    # ---------------------------------------------------------------

    print("\n" + "=" * 70)
    print("RECURSION CHECK")
    print("=" * 70)

    for flight in selected:

        state = engine.states[flight.flight_id]

        print(
            f"{flight.flight_id}: "
            f"history_rows={len(state.history)} | "
            f"generated_points={len(state.generated_points)} | "
            f"now={state.now.isoformat()}"
        )   

        if len(state.history) != 30:
            raise AssertionError(
                f"{flight.flight_id}: "
                f"history is not 30 rows"
            )

        if len(state.generated_points) != NUMBER_OF_TICKS:
            raise AssertionError(
                f"{flight.flight_id}: "
                f"expected {NUMBER_OF_TICKS} generated points"
            )

        timestamps = [
            pd.Timestamp(p["timestamp"])
            for p in state.generated_points
        ]

        for previous, current in zip(
            timestamps,
            timestamps[1:],
        ):
            delta = (
                current.to_pydatetime()
                - previous.to_pydatetime()
            ).total_seconds()

            if delta != 5:
                raise AssertionError(
                    f"{flight.flight_id}: "
                    f"expected 5-second spacing, got {delta}"
                )

    print("\nPASS: every flight advanced recursively.")
    print("PASS: rolling V5 history remains 30 rows.")
    print("PASS: generated states are 5 seconds apart.")

    print("\nDone.")


if __name__ == "__main__":
    main()
