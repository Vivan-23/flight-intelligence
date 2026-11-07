from v6_simulation.simulation import build_seven_weeks
from v6_simulation.validator import validate_schedule


def main():
    print("=" * 70)
    print("V6 — 7-WEEK POPULATION VALIDATION")
    print("=" * 70)

    result = build_seven_weeks(
        start_date="2026-09-07",
        seed=42,
    )

    base_week = result["base_week"]
    weeks = result["weeks"]
    reports = result["reports"]
    events = result["events"]

    print(f"Base week flights : {len(base_week)}")
    print(f"Weeks generated   : {len(weeks)}")
    print(f"Reports generated: {len(reports)}")
    print(f"Event sets        : {len(events)}")
    print()

    all_ids = []

    for i, flights in enumerate(weeks, start=1):
        active = [f for f in flights if f.status != "CANCELLED"]
        cancelled = [f for f in flights if f.status == "CANCELLED"]

        statuses = {}
        for flight in flights:
            statuses[flight.status] = statuses.get(flight.status, 0) + 1

        report = validate_schedule(flights)

        print(f"Week {i}")
        print(f"  Total flights : {len(flights)}")
        print(f"  Active        : {len(active)}")
        print(f"  Cancelled     : {len(cancelled)}")
        print(f"  Statuses      : {statuses}")
        print(f"  Valid         : {report.ok}")
        if report.errors:
                print(f"  Errors        : {report.errors}")

        if report.warnings:
            print(f"  Warnings      : {report.warnings}")

        all_ids.extend(f.flight_id for f in flights)

    print()
    print("=" * 70)
    print("GLOBAL CHECKS")
    print("=" * 70)

    checks = {
        "7 weeks generated": len(weeks) == 7,
        "7 reports generated": len(reports) == 7,
        "7 event sets generated": len(events) == 7,
        "Base week has 630 flights": len(base_week) == 630,
        "Every week has flights": all(len(w) > 0 for w in weeks),
        "Flight IDs are globally unique": len(all_ids) == len(set(all_ids)),
        "No missing flight IDs": all(bool(f.flight_id) for w in weeks for f in w),
    }

    passed = True

    for name, ok in checks.items():
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        if not ok:
            passed = False

    print()

    if passed:
        print("V6 7-WEEK POPULATION VALIDATION: PASS")
    else:
        print("V6 7-WEEK POPULATION VALIDATION: FAIL")
        raise SystemExit(1)


if __name__ == "__main__":
    main()