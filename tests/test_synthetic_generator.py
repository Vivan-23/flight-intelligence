from __future__ import annotations

import importlib.util
import math
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


generator = load_module("generate_synthetic_trajectories", PROJECT_ROOT / "scripts" / "generate_synthetic_trajectories.py")
auditor = load_module("audit_synthetic_trajectories", PROJECT_ROOT / "scripts" / "audit_synthetic_trajectories.py")


class SyntheticGeneratorTests(unittest.TestCase):
    def run_small_generation(self, seed: int) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "synthetic"
            stats = generator.generate_dataset(
                Namespace(
                    input_dir=str(PROJECT_ROOT / "data" / "gold"),
                    output_dir=str(out),
                    seed=seed,
                    num_trajectories=6,
                    internal_timestep=20,
                    sampling_interval=20,
                    validation=True,
                    overwrite=True,
                )
            )
            points = pd.read_parquet(out / "trajectory_points.parquet")
            metadata = pd.read_parquet(out / "trajectory_metadata.parquet")
            return points, metadata, stats

    def test_physical_consistency_and_schema(self) -> None:
        points, metadata, stats = self.run_small_generation(seed=123)
        issues, trajectory_summary = auditor.validate(points, metadata)

        self.assertTrue(issues[issues["level"] == "HARD_FAIL"].empty if not issues.empty else True)
        self.assertEqual(stats["synthetic_accepted_trajectories"], 6)
        self.assertEqual(set(points["source_type"]), {"synthetic"})
        self.assertEqual(set(metadata["source_type"]), {"synthetic"})
        self.assertNotIn("heading_deg", points.columns)
        self.assertFalse(points[generator.CONTINUOUS_FEATURES].replace([float("inf"), float("-inf")], pd.NA).isna().any().any())
        self.assertTrue(points["latitude"].between(-90, 90).all())
        self.assertTrue(points["longitude"].between(-180, 180).all())
        self.assertTrue(points["track_deg"].between(0, 360).all())
        self.assertTrue((points["ground_speed_kt"] >= 0).all())
        self.assertTrue((metadata["detour_ratio"] >= 1.0).all())
        self.assertTrue((metadata["great_circle_distance_km"] <= metadata["max_range_km"] * 0.85).all())
        self.assertTrue(trajectory_summary["phase_order_ok"].all())
        self.assertTrue(trajectory_summary["aircraft_range_ok"].all())

        for _, group in points.groupby("trajectory_id"):
            self.assertTrue(group["timestamp_utc"].is_monotonic_increasing)
            self.assertFalse(group["timestamp_utc"].duplicated().any())
            self.assertEqual(group["phase"].iloc[-1], "arrival")
            moving = group["delta_time_seconds"] > 0
            implied_kt = group.loc[moving, "horizontal_distance_km"] / (group.loc[moving, "delta_time_seconds"] / 3600.0) / generator.KM_PER_NM
            max_speed_error = (implied_kt - group.loc[moving, "ground_speed_kt"]).abs().max()
            self.assertTrue(math.isfinite(max_speed_error))
            self.assertLess(max_speed_error, 1e-9)
            implied_vs = group.loc[moving, "vertical_distance_ft"] / group.loc[moving, "delta_time_seconds"] * 60
            self.assertLess((implied_vs - group.loc[moving, "vertical_speed_fpm"]).abs().max(), 1e-9)

        split_sets = [set(points.loc[points["split"] == split, "trajectory_id"]) for split in ["train", "validation", "test"]]
        self.assertFalse(split_sets[0] & split_sets[1])
        self.assertFalse(split_sets[0] & split_sets[2])
        self.assertFalse(split_sets[1] & split_sets[2])

    def test_reproducible_with_fixed_seed(self) -> None:
        points_a, metadata_a, _ = self.run_small_generation(seed=777)
        points_b, metadata_b, _ = self.run_small_generation(seed=777)
        pd.testing.assert_frame_equal(points_a.reset_index(drop=True), points_b.reset_index(drop=True))
        pd.testing.assert_frame_equal(metadata_a.reset_index(drop=True), metadata_b.reset_index(drop=True))

    def test_validator_catches_bad_horizontal_kinematics(self) -> None:
        points, metadata, _ = self.run_small_generation(seed=999)
        bad = points.copy()
        idx = bad[bad["delta_time_seconds"] > 0].index[0]
        bad.loc[idx, "ground_speed_kt"] = bad.loc[idx, "ground_speed_kt"] * 3
        issues, _ = auditor.validate(bad, metadata)
        self.assertIn("HORIZONTAL_KINEMATIC_INCONSISTENCY", set(issues["code"]))


if __name__ == "__main__":
    unittest.main()
