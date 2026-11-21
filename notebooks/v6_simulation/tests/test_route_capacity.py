from dataclasses import replace
from datetime import timedelta
import unittest
from v6_simulation.scheduler import build_base_week
from v6_simulation.route_capacity import (MAX_AIRBORNE, ROUTE_SEPARATION_MINUTES, peak_airborne,
    reserve_departure, route_conflicts, serialize_schedule)
from v6_simulation.simulation import build_seven_weeks
from v6_simulation.config import V6Config
from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
from v5_seed_builder import make_v5_seed
from test_scheduled_engine import fixed_predictor

class RouteCapacityTests(unittest.TestCase):
    def setUp(self):
        self.first=replace(build_base_week()[0],aircraft_id='')
        self.second=replace(self.first,flight_id='SECOND',airline='SG')
    def test_same_route_departures_are_spaced_and_duration_preserved(self):
        flights,_=serialize_schedule([self.second,self.first])
        a,b=sorted(flights,key=lambda f:f.actual_departure)
        self.assertEqual(b.actual_departure-a.actual_departure,timedelta(minutes=ROUTE_SEPARATION_MINUTES))
        self.assertEqual(b.actual_arrival-b.actual_departure,self.second.actual_arrival-self.second.actual_departure)
        self.assertFalse(route_conflicts(flights))
    def test_reverse_route_and_cancellation_do_not_block(self):
        reverse=replace(self.first,origin=self.first.destination,destination=self.first.origin)
        self.assertEqual(reserve_departure(self.second,[reverse]).actual_departure,self.second.actual_departure)
        self.assertEqual(reserve_departure(self.second,[replace(self.first,status='CANCELLED')]).actual_departure,self.second.actual_departure)
    def test_too_close_booked_departure_pushes_flight_behind_it(self):
        later=replace(self.first,actual_departure=self.first.actual_departure+timedelta(minutes=5),actual_arrival=self.first.actual_arrival+timedelta(minutes=5))
        self.assertEqual(reserve_departure(self.second,[later]).actual_departure,later.actual_departure+timedelta(minutes=ROUTE_SEPARATION_MINUTES))
    def test_engine_rejects_unspaced_departures(self):
        with self.assertRaisesRegex(ValueError,'closer than'):
            ScheduledRealtimeEngine([self.first,self.second],{},fixed_predictor,start_time=self.first.actual_departure)
    def test_several_aircraft_can_fly_one_route_in_trail(self):
        flights,_=serialize_schedule([self.first,self.second])
        seeds={f.flight_id:make_v5_seed(f,seed=42) for f in flights}
        start=min(f.actual_departure for f in flights)
        engine=ScheduledRealtimeEngine(flights,seeds,fixed_predictor,start_time=start-timedelta(seconds=10))
        counts=[engine.step()['flight_count'] for _ in range(120)]
        self.assertEqual(max(counts),2)
    def test_network_airborne_cap_holds_with_ground_delays(self):
        week=build_base_week()
        start=min(f.actual_departure for f in week)
        routes={}
        for f in week:
            routes.setdefault((f.origin,f.destination),f)
        burst=[replace(f,aircraft_id='',actual_departure=start,actual_arrival=start+(f.actual_arrival-f.actual_departure),
                       scheduled_departure=start,scheduled_arrival=start+(f.actual_arrival-f.actual_departure))
               for f in list(routes.values())[:12]]
        flights,_=serialize_schedule(burst,max_airborne=5)
        self.assertLessEqual(peak_airborne(flights),5)
        self.assertEqual(sum(f.delay_minutes==0 for f in flights),5)
    def test_randomized_weeks_respect_all_capacity_rules(self):
        sim=build_seven_weeks(config=V6Config(traffic_multiplier=6))
        for flights,report in zip(sim['weeks'],sim['reports']):
            self.assertFalse(route_conflicts(flights)); self.assertTrue(report.ok,report.errors[:3])
            self.assertLessEqual(report.stats['peak_airborne'],MAX_AIRBORNE)
            self.assertGreater(report.stats['international'],0.15*report.stats['active_flights'])
