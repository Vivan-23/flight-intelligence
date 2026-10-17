import time
from collections import Counter

from v6_simulation.simulation import build_seven_weeks
from v6_simulation.v5_adapter import V5TrajectoryAdapter, run_v5_batch
from v5_seed_builder import make_v5_seed
from run_v6 import find_v5_notebook, load_v5_generator


def select_representative_flights(weeks, count=20):
    """
    Select a deterministic sample across all 7 weeks.

    Prefer EXTRA flights so stochastic additions are represented,
    then round-robin through active scheduled flights.
    """
    selected = []

    weekly_active = {
        week_number: [
            f for f in flights
            if f.status != "CANCELLED"
        ]
        for week_number, flights in enumerate(weeks, start=1)
    }

    # Include EXTRA flights first.
    extras = [
        f
        for flights in weekly_active.values()
        for f in flights
        if f.status == "EXTRA"
    ]

    selected.extend(extras[:count])

    indexes = {week: 0 for week in weekly_active}

    while len(selected) < count:
        added = False

        for week_number in range(1, len(weeks) + 1):
            candidates = weekly_active[week_number]

            while indexes[week_number] < len(candidates):
                flight = candidates[indexes[week_number]]
                indexes[week_number] += 1

                if flight in selected:
                    continue

                selected.append(flight)
                added = True
                break

            if len(selected) >= count:
                break

        if not added:
            break

    return selected[:count]


def main():
    print("=" * 70)
    print("V6 → V5 REPRESENTATIVE INTEGRATION TEST")
    print("=" * 70)

    # ---------------------------------------------------------------
    # 1. Build the seven-week synthetic V6 world.
    # ---------------------------------------------------------------

    print("\nBuilding 7-week V6 world...")

    world = build_seven_weeks(
        start_date="2026-09-07",
        seed=42,
    )

    weeks = world["weeks"]

    print(f"7-week populations: {[len(w) for w in weeks]}")

    # ---------------------------------------------------------------
    # 2. Select representative active flights.
    # ---------------------------------------------------------------

    selected = select_representative_flights(
        weeks,
        count=20,
    )

    print(f"Selected flights: {len(selected)}")

    print("\nSelected population:")

    for flight in selected:
        print(
            f"  Week {flight.week}: "
            f"{flight.flight_id} | "
            f"{flight.origin} → {flight.destination} | "
            f"{flight.status}"
        )

    # ---------------------------------------------------------------
    # 3. Load the EXISTING V5 notebook.
    # ---------------------------------------------------------------

    print("\nLocating V5 notebook...")

    notebook_path = find_v5_notebook(None)

    print(f"V5 notebook: {notebook_path}")

    print("\nLoading existing V5 generator...")

    generator, _ = load_v5_generator(notebook_path)

    # ---------------------------------------------------------------
    # 4. Create V6 → V5 adapter.
    # ---------------------------------------------------------------

    adapter = V5TrajectoryAdapter(
        seed_builder=make_v5_seed,
        generator=generator,
    )

    # ---------------------------------------------------------------
    # 5. Run representative population through V5.
    # ---------------------------------------------------------------

    print("\nRunning V5...")
    print("-" * 70)

    results = {}
    errors = {}

    def on_result(flight, result):
        results[flight.flight_id] = result

    def on_error(flight, exc):
        errors[flight.flight_id] = exc

    start = time.perf_counter()

    batch_results = run_v5_batch(
    	selected,
    	adapter,
    	on_result=on_result,
    	on_error=on_error,
    	max_steps=3000,
    	tabpfn_interval=75,
	)

    elapsed = time.perf_counter() - start

    print("-" * 70)
    print(f"Total V5 runtime: {elapsed:.2f}s")

    # ---------------------------------------------------------------
    # 6. Inspect results.
    # ---------------------------------------------------------------

    print("\nRESULTS")
    print("=" * 70)

    reached_count = 0
    trajectory_count = 0

    for flight in selected:
        result = batch_results.get(flight.flight_id)

        if result is None:
            print(
                f"[FAIL] {flight.flight_id} "
                f"{flight.origin} → {flight.destination} "
                f"| No trajectory"
            )
            continue

        trajectory, reached = result

        trajectory_count += 1

        if reached:
            reached_count += 1

        print(
            f"[{'PASS' if reached else 'WARN'}] "
            f"{flight.flight_id} | "
            f"{flight.origin} → {flight.destination} | "
            f"{len(trajectory)} points | "
            f"reached={reached}"
        )

    # ---------------------------------------------------------------
    # 7. Report errors.
    # ---------------------------------------------------------------

    if errors:
        print("\nV5 ERRORS")
        print("=" * 70)

        for flight_id, exc in errors.items():
            print(
                f"[FAIL] {flight_id}: "
                f"{type(exc).__name__}: {exc}"
            )

    # ---------------------------------------------------------------
    # 8. Summary.
    # ---------------------------------------------------------------

    print("\nSUMMARY")
    print("=" * 70)

    status_counts = Counter(
        f.status for f in selected
    )

    print(f"Flights selected : {len(selected)}")
    print(f"Status breakdown : {dict(status_counts)}")
    print(f"V5 trajectories  : {trajectory_count}")
    print(f"V5 errors        : {len(errors)}")
    print(f"Reached          : {reached_count}")
    print(f"Runtime          : {elapsed:.2f}s")

    if selected:
        print(
            f"Avg / flight     : "
            f"{elapsed / len(selected):.2f}s"
        )

    # ---------------------------------------------------------------
    # 9. Integration invariants.
    # ---------------------------------------------------------------

    assert len(selected) == 20, (
        f"Expected 20 selected flights, got {len(selected)}"
    )

    assert all(
        f.status != "CANCELLED"
        for f in selected
    ), "Cancelled flight was selected for V5."

    assert len(errors) == 0, (
        f"V5 produced {len(errors)} errors."
    )

    assert len(batch_results) == len(selected), (
        "Not every selected flight produced a V5 result."
    )

    print("\nV6 → V5 REPRESENTATIVE INTEGRATION: PASS")


if __name__ == "__main__":
    main()