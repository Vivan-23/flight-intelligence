from datetime import datetime, timezone
from types import SimpleNamespace
import unittest

import pandas as pd

from v6_simulation.checkpoint import rebase_template


class CheckpointTemplateTests(unittest.TestCase):
    def test_template_rebase_preserves_relative_flight_progress(self):
        source_now = datetime(2026, 12, 20, 4, 0, tzinfo=timezone.utc)
        source_departure = datetime(2026, 12, 19, 23, 0, tzinfo=timezone.utc)
        snapshot = {
            "now": source_now,
            "signature": {"start_date": "2026-12-07"},
            "flights": [SimpleNamespace(
                scheduled_departure=source_departure,
                scheduled_arrival=datetime(2026, 12, 20, 2, 0, tzinfo=timezone.utc),
                actual_departure=source_departure,
                actual_arrival=datetime(2026, 12, 20, 2, 0, tzinfo=timezone.utc),
            )],
            "states": {
                "F1": {
                    "history": pd.DataFrame({"timestamp_utc": [source_departure]}),
                    "now": source_now,
                    "v5": {"timestamp": source_now},
                }
            },
            "pending_snapshot": None,
            "pending_arrivals": [],
        }
        target = datetime(2027, 1, 2, 4, 0, tzinfo=timezone.utc)

        rebased = rebase_template(snapshot, target)

        self.assertEqual(rebased["now"], target)
        self.assertEqual(
            rebased["flights"][0].actual_departure,
            datetime(2027, 1, 1, 23, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(rebased["signature"]["start_date"], "2026-12-20")
        self.assertEqual(
            rebased["states"]["F1"]["history"].iloc[0]["timestamp_utc"],
            pd.Timestamp("2027-01-01T23:00:00Z"),
        )
