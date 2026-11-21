from dataclasses import replace
from datetime import timedelta
import unittest
from v6_simulation.scheduler import build_base_week
from v6_simulation.route_capacity import reserve_departure, serialize_schedule, route_conflicts
from v6_simulation.simulation import build_seven_weeks
from v6_simulation.config import V6Config
from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
from v5_seed_builder import make_v5_seed
from test_scheduled_engine import fixed_predictor

class RouteCapacityTests(unittest.TestCase):
    def setUp(self):
        self.first=replace(build_base_week()[0],aircraft_id='')
        self.second=replace(self.first,flight_id='SECOND',airline='SG')
    def test_serializes_all_airlines_and_preserves_duration(self):
        flights,_=serialize_schedule([self.second,self.first])
        a,b=sorted(flights,key=lambda f:f.actual_departure)
        self.assertEqual(b.actual_departure,a.actual_arrival)
        self.assertEqual(b.actual_arrival-b.actual_departure,self.second.actual_arrival-self.second.actual_departure)
        self.assertFalse(route_conflicts(flights))
    def test_reverse_route_and_cancellation_do_not_block(self):
        reverse=replace(self.first,origin=self.first.destination,destination=self.first.origin)
        self.assertEqual(reserve_departure(self.second,[reverse]).actual_departure,self.second.actual_departure)
        self.assertEqual(reserve_departure(self.second,[replace(self.first,status='CANCELLED')]).actual_departure,self.second.actual_departure)
    def test_booked_future_slot_is_not_overlapped(self):
        later=replace(self.first,actual_departure=self.first.actual_departure+timedelta(minutes=30),actual_arrival=self.first.actual_arrival+timedelta(minutes=30))
        self.assertEqual(reserve_departure(self.second,[later]).actual_departure,later.actual_arrival)
    def test_engine_rejects_unreserved_overlap(self):
        with self.assertRaisesRegex(ValueError,'route overlap'):
            ScheduledRealtimeEngine([self.first,self.second],{},fixed_predictor,start_time=self.first.actual_departure)
    def test_route_handoff_emits_only_one_aircraft(self):
        flights,_=serialize_schedule([self.first,self.second])
        seeds={f.flight_id:make_v5_seed(f,seed=42) for f in flights}
        engine=ScheduledRealtimeEngine(flights,seeds,fixed_predictor,start_time=flights[0].actual_departure-timedelta(seconds=10))
        for _ in range(int((flights[1].actual_arrival-flights[0].actual_departure).total_seconds()/10)):
            self.assertLessEqual(engine.step()['flight_count'],1)
    def test_randomized_weeks_have_no_route_or_tail_conflicts(self):
        sim=build_seven_weeks(config=V6Config(traffic_multiplier=4))
        for flights,report in zip(sim['weeks'],sim['reports']):
            self.assertFalse(route_conflicts(flights)); self.assertTrue(report.ok,report.errors[:3])
