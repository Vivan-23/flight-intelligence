"""Regression tests for the ML-gold build."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_ml_gold_dataset.py"
SPEC = importlib.util.spec_from_file_location("ml_gold", SCRIPT)
ml_gold = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(ml_gold)


class GoldBuildTests(unittest.TestCase):
    def test_build_preserves_observed_points_and_rejects_metadata_only_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "points.csv"
            pd.DataFrame([
                {"trajectory_id": "t1", "observation_time": "2026-01-01T00:00:00Z", "latitude": "10", "longitude": "20", "altitude_ft": "1000", "heading_deg": "90", "aircraft_id": "abc"},
                {"trajectory_id": "t1", "observation_time": "2026-01-01T00:10:00Z", "latitude": "10.1", "longitude": "20.1", "altitude_ft": "2000", "heading_deg": "95", "aircraft_id": "abc"},
                {"trajectory_id": "t1", "observation_time": "2026-01-01T00:10:00Z", "latitude": "10.1", "longitude": "20.1", "altitude_ft": "2000", "heading_deg": "95", "aircraft_id": "abc"},
                {"trajectory_id": "metadata_only", "observation_time": "2026-01-01T00:00:00Z", "latitude": "", "longitude": "", "aircraft_id": "def"},
            ]).to_csv(source, index=False)
            output = root / "gold"
            stats = ml_gold.build([source], output)
            points = pd.read_parquet(output / "trajectory_points.parquet")
            rejected = pd.read_parquet(output / "rejected_records.parquet")
            self.assertEqual(stats["deduplicated_rows_removed"], 1)
            self.assertEqual(len(points), 2)
            self.assertEqual(len(rejected), 1)
            self.assertTrue(points.timestamp_utc.notna().all())
            self.assertEqual(json.loads((output / "normalization.json").read_text())["latitude"]["fit_split"], "train")


if __name__ == "__main__":
    unittest.main()
