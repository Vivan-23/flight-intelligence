"""Extract per-tick cost from the running worker's logs (scaling experiment).

The worker logs a timing breakdown every 30 ticks. This collects those lines
into a CSV and summarises cost against the number of airborne aircraft.

Usage:
    python scripts/bench/tick_profile.py [--since 24h] [--out outputs/bench/tick_profile.csv]
"""
import argparse
import csv
import re
import statistics
import subprocess
from collections import defaultdict
from pathlib import Path

LINE = re.compile(
    r"tick=(?P<tick>\d+) \| (?P<sim>\S+) \| active=(?P<active>\d+) \| work=(?P<work>[\d.]+)s"
    r" \| step=(?P<step>[\d.]+) \(gru=(?P<gru>[\d.]+) hgb=(?P<hgb>[\d.]+)"
    r"(?: tabpfn=[\d.]+x\d+)? physics=(?P<physics>[\d.]+) overhead=(?P<overhead>-?[\d.]+)\)"
    r" publish=(?P<publish>[\d.]+) controls=(?P<controls>[\d.]+) checkpoint=(?P<checkpoint>[\d.]+)"
)
FIELDS = ["tick", "sim", "active", "work", "step", "gru", "hgb", "physics",
          "overhead", "publish", "controls", "checkpoint", "run"]


def collect(since):
    logs = subprocess.run(
        ["docker", "compose", "logs", "--no-color", "--since", since, "simulation"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    ).stdout
    rows, run = [], 0
    for line in logs.splitlines():
        if "Restored simulation tick" in line or "starting a new run" in line:
            run += 1
        m = LINE.search(line)
        if m:
            row = {k: m.group(k) for k in FIELDS if k != "run"}
            row["run"] = run
            rows.append(row)
    return rows


def summarise(rows, bucket=25):
    groups = defaultdict(list)
    for r in rows:
        if float(r["checkpoint"]) > 0:      # report checkpoint ticks separately
            continue
        groups[int(r["active"]) // bucket * bucket].append(r)
    print(f"{'airborne':>10} {'n':>4} {'work p50':>9} {'work p95':>9} "
          f"{'gru':>7} {'hgb':>7} {'physics':>8} {'engine':>8} {'publish':>8}")
    for low in sorted(groups):
        g = groups[low]
        def med(k): return statistics.median(float(r[k]) for r in g)
        works = sorted(float(r["work"]) for r in g)
        p95 = works[min(len(works) - 1, int(0.95 * len(works)))]
        print(f"{low:>4}-{low + bucket - 1:<5} {len(g):>4} {med('work'):>9.3f} {p95:>9.3f} "
              f"{med('gru'):>7.3f} {med('hgb'):>7.3f} {med('physics'):>8.3f} "
              f"{med('overhead'):>8.3f} {med('publish'):>8.3f}")
    ck = [float(r["checkpoint"]) for r in rows if float(r["checkpoint"]) > 0]
    if ck:
        print(f"checkpoint saves: n={len(ck)} median={statistics.median(ck):.3f}s max={max(ck):.3f}s")
    over = sum(float(r["work"]) > 1.0 for r in rows)
    print(f"ticks over the 1 s budget: {over}/{len(rows)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--since", default="24h")
    parser.add_argument("--out", default="outputs/bench/tick_profile.csv")
    args = parser.parse_args()
    rows = collect(args.since)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} samples -> {out}")
    if rows:
        summarise(rows)


if __name__ == "__main__":
    main()
