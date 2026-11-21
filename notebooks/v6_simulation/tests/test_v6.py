import unittest

from v6_simulation.scheduler import build_base_week
from v6_simulation.randomizer import randomize_week
from v6_simulation.validator import validate_schedule
from v6_simulation.simulation import build_seven_weeks, export_simulation
from v6_simulation.v5_adapter import V5TrajectoryAdapter, run_v5_batch

class TestV6(unittest.TestCase):
    def test_base_week_is_valid_and_repeatable(self):
        a=build_base_week("2026-09-07")
        b=build_base_week("2026-09-07")
        self.assertEqual([x.to_dict() for x in a],[x.to_dict() for x in b])
        r=validate_schedule(a)
        self.assertTrue(r.ok,r.errors)
        self.assertGreater(len(a),100)

    def test_randomizer_preserves_base_population_identity(self):
        base=build_base_week("2026-09-07")
        week2,events=randomize_week(base,2,2042)
        base_ids={f.base_flight_id for f in base}
        week2_base={f.base_flight_id for f in week2 if not f.extra_flight}
        self.assertEqual(base_ids,week2_base)
        self.assertTrue(all(f.week==2 for f in week2))

    def test_scenario_weeks_occupy_consecutive_calendar_weeks(self):
        from datetime import timedelta
        sim=build_seven_weeks(seed=42)
        base_start=min(f.scheduled_departure for f in sim["weeks"][0]).replace(hour=0,minute=0,second=0,microsecond=0)
        for index,week in enumerate(sim["weeks"]):
            start=base_start+timedelta(days=7*index)
            end=start+timedelta(days=7)
            self.assertTrue(all(start<=f.scheduled_departure<end for f in week), index+1)

    def test_seed_is_reproducible(self):
        base=build_base_week("2026-09-07")
        a,_=randomize_week(base,3,99)
        b,_=randomize_week(base,3,99)
        self.assertEqual([x.to_dict() for x in a],[x.to_dict() for x in b])

    def test_different_seed_changes_world(self):
        base=build_base_week("2026-09-07")
        a,_=randomize_week(base,2,1)
        b,_=randomize_week(base,2,2)
        self.assertNotEqual([x.to_dict() for x in a],[x.to_dict() for x in b])

    def test_v5_adapter_scales_over_flight_instances(self):
        base=build_base_week("2026-09-07")
        calls=[]
        def seed_builder(f): return {"flight_id":f.flight_id}
        def generator(seed, lat, lon):
            calls.append((seed["flight_id"],lat,lon))
            return {"ok":True}
        adapter=V5TrajectoryAdapter(seed_builder,generator)
        results=run_v5_batch(base[:8],adapter)
        self.assertEqual(len(results),8)
        self.assertEqual(len(calls),8)

    def test_seven_weeks(self):
        sim=build_seven_weeks(seed=42)
        self.assertEqual(len(sim["weeks"]),7)
        self.assertTrue(all(r.ok for r in sim["reports"]))
        self.assertEqual(len(sim["base_week"]),len([f for f in sim["weeks"][1] if not f.extra_flight]))
    def test_seven_weeks_have_no_turnaround_conflicts(self):
        sim = build_seven_weeks(seed=42)

        for report in sim["reports"]:
            conflicts = [
                item for item in report.errors + report.warnings
                if "turnaround conflict" in item
            ]
            self.assertEqual(conflicts, [], conflicts)

if __name__=="__main__":
    unittest.main()
