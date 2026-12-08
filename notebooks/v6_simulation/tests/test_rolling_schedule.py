import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

from v6_simulation.rolling_schedule import RollingSchedule, rolling_base


class RollingTests(unittest.TestCase):
    def test_stable_future_base_ids_and_cutoff(self):
        now = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
        cutoff = datetime(2026, 12, 14, tzinfo=timezone.utc)
        first = list(rolling_base(now, cutoff, 1, 'rtest'))
        self.assertTrue(first)
        self.assertTrue(all(f.scheduled_departure >= cutoff for f in first))
        self.assertEqual([f.flight_id for f in first], [f.flight_id for f in rolling_base(now, cutoff, 1, 'rtest')])
        self.assertEqual(len(first), len({f.flight_id for f in first}))

    def test_retry_and_day_rollover_are_idempotent(self):
        now = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
        engine = SimpleNamespace(now=now, flights={}, states={})
        publisher = SimpleNamespace(provision=Mock(side_effect=[RuntimeError('offline'), None]))
        predictor = SimpleNamespace(states={})
        agent = SimpleNamespace(engine=engine, predictor=predictor, publisher=publisher,
                                _seed=lambda flight: (object(), object()))
        rolling = RollingSchedule(agent, '2026-11-30', 2, 1, 'rtest', batch_size=1)
        with self.assertRaises(RuntimeError): rolling.tick()
        expected = rolling.pending[0].flight_id
        rolling.tick()
        self.assertIn(expected, engine.flights)
        engine.now += timedelta(days=1)
        rolling.batch_size = 0
        rolling.tick()
        ids = [f.flight_id for f in rolling.pending]
        self.assertNotIn(expected, ids)
        self.assertEqual(len(ids), len(set(ids)))

if __name__ == '__main__': unittest.main()
