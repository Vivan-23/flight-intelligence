from datetime import datetime, timezone
import unittest

from v6_simulation.bootstrap_time import resolve_base_start_date


class BootstrapTimeTests(unittest.TestCase):
    def test_auto_dates_selected_week_to_today(self):
        value = resolve_base_start_date(
            "auto", week=2, now=datetime(2027, 1, 2, tzinfo=timezone.utc)
        )
        self.assertEqual(value, "2026-12-26")

    def test_auto_reuses_durable_checkpoint_date(self):
        value = resolve_base_start_date(
            "auto",
            week=2,
            existing_signature={"start_date": "2026-12-07"},
            now=datetime(2027, 1, 2, tzinfo=timezone.utc),
        )
        self.assertEqual(value, "2026-12-07")

    def test_explicit_date_is_preserved(self):
        self.assertEqual(
            resolve_base_start_date("2027-01-10", week=1), "2027-01-10"
        )
