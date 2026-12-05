"""Generate small illustrative trajectory splits without external data.

These generic synthetic trajectories are for trying the software. They do
not reproduce the reference model's training data or reported experiments.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import generate_synthetic_trajectories as generator


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("data/gold/synthetic"))
    parser.add_argument("--trajectories", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.trajectories < 10:
        parser.error("at least 10 trajectories are required for three splits")
    if args.output_dir.exists():
        parser.error(f"output directory already exists: {args.output_dir}")

    airports = {
        "VIDP": generator.Airport("VIDP", 28.5562, 77.1000, 777),
        "VABB": generator.Airport("VABB", 19.0896, 72.8656, 39),
        "VOBL": generator.Airport("VOBL", 13.1986, 77.7066, 3000),
    }
    routes = []
    for origin, destination in (("VIDP", "VABB"), ("VABB", "VIDP"),
                                ("VIDP", "VOBL"), ("VOBL", "VIDP")):
        a, b = airports[origin], airports[destination]
        routes.append({"origin_icao": origin, "destination_icao": destination,
                       "route": f"{origin}-{destination}", "weight": 1,
                       "great_circle_distance_km": generator.haversine_km(a.lat, a.lon, b.lat, b.lon)})
    calibration = {
        "routes": pd.DataFrame(routes),
        "aircraft": pd.DataFrame([{"aircraft_model": "A320", "weight": 1}]),
        "cruise_altitude_median": 35000, "cruise_altitude_std": 2500,
        "cruise_speed_median": 455, "cruise_speed_std": 35,
    }
    rng = np.random.default_rng(args.seed)
    points, metadata = [], []
    for attempt in range(1, args.trajectories * 3 + 1):
        trajectory, info, _ = generator.simulate_one(attempt, calibration, airports, rng, 20, 20)
        if trajectory is not None and info is not None:
            points.append(trajectory)
            metadata.append(info)
        if len(points) == args.trajectories:
            break
    if len(points) != args.trajectories:
        raise RuntimeError(f"Only generated {len(points)} valid trajectories")
    assignments = generator.assign_splits(pd.DataFrame(metadata))
    combined = pd.concat(points, ignore_index=True)
    combined["split"] = combined["trajectory_id"].map(assignments.set_index("trajectory_id")["split"])
    args.output_dir.mkdir(parents=True, exist_ok=False)
    for split in ("train", "validation", "test"):
        subset = combined.loc[combined["split"] == split, generator.POINT_COLUMNS]
        subset.to_parquet(args.output_dir / f"{split}.parquet", index=False)
        print(f"{split}: {len(subset)} rows")


if __name__ == "__main__":
    main()
