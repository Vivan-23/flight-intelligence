"""Check smoothness of trajectories stored by the running stack (via the API).

For each sampled flight it reads the recorded path and reports per-step jumps
of vertical rate, speed and heading (derived from positions), plus whether the
distance between consecutive points matches the reported ground speed.
Usage: python scripts/live_smoothness_check.py [base_url] [flights]
"""
import json
import math
import sys

import requests

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
LIMIT = int(sys.argv[2]) if len(sys.argv) > 2 else 15


def get(path, **params):
    r = requests.get(BASE + path, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def bearing(a, b):
    p1, p2 = math.radians(a["latitude"]), math.radians(b["latitude"])
    dl = math.radians(b["longitude"] - a["longitude"])
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return math.degrees(math.atan2(y, x)) % 360


def km(a, b):
    p1, p2 = math.radians(a["latitude"]), math.radians(b["latitude"])
    dp, dl = p2 - p1, math.radians(b["longitude"] - a["longitude"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


def points_of(payload):
    if isinstance(payload, dict):
        for key in ("points", "items", "path"):
            if key in payload:
                return payload[key]
    return payload


def analyse(points):
    pts = sorted(points, key=lambda p: p["timestampUtc"])
    dv, ds, dh, pos_err, gaps = [], [], [], [], 0
    prev_track = None
    from datetime import datetime
    def t(p): return datetime.fromisoformat(p["timestampUtc"].replace("Z", "+00:00"))
    for a, b in zip(pts, pts[1:]):
        dt = (t(b) - t(a)).total_seconds()
        if dt != 10:
            gaps += 1
            prev_track = None
            continue
        dv.append(abs(b["verticalRateFpm"] - a["verticalRateFpm"]))
        ds.append(abs(b["groundSpeedKt"] - a["groundSpeedKt"]))
        expected = (a["groundSpeedKt"] + b["groundSpeedKt"]) / 2 * 1.852 * dt / 3600
        pos_err.append(abs(km(a, b) - expected) * 1000)
        track = bearing(a, b)
        if prev_track is not None:
            dh.append(abs((track - prev_track + 180) % 360 - 180))
        prev_track = track
    def mx(x): return round(max(x), 3) if x else None
    return {"points": len(pts), "gaps": gaps, "max_dvrate_fpm": mx(dv), "max_dspeed_kt": mx(ds),
            "max_dheading_deg": mx(dh), "max_position_error_m": mx(pos_err)}


def main():
    prefix = get("/api/simulation-control/status").get("flightPrefix")
    states = get("/api/flight-states", page=1, pageSize=200, runPrefix=prefix)
    items = states.get("items", states)
    report = []
    for s in items[:LIMIT]:
        path = points_of(get(f"/api/flight-trajectory-points/flight/{s['flightId']}/covered-path"))
        if len(path) < 5:
            continue
        r = analyse(path)
        r["flightId"] = s["flightId"]
        report.append(r)
        print(json.dumps(r))
    keys = ["max_dvrate_fpm", "max_dspeed_kt", "max_dheading_deg", "max_position_error_m"]
    print("WORST", json.dumps({k: max((r[k] or 0) for r in report) for k in keys}),
          "flights", len(report), "gaps", sum(r["gaps"] for r in report))


if __name__ == "__main__":
    main()
