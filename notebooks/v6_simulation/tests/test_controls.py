from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock
import unittest
import uuid
from v6_simulation.control_agent import ControlAgent, RejectedCommand
from v6_simulation.scheduler import build_base_week
from v6_simulation.v5_realtime_adapter import V5RealtimePredictor
from v5_seed_builder import make_v5_seed

class FakeV5:
    def __init__(self, fid, seed, lat, lon): self.fid=fid; self.seed=seed; self.lat=lat; self.lon=lon
class ControlTests(unittest.TestCase):
    def setUp(self):
        self.flight=build_base_week("2026-11-30")[0]
        self.engine=SimpleNamespace(now=self.flight.actual_departure-timedelta(minutes=20), simulation_step_seconds=10, flights={self.flight.flight_id:self.flight}, states={})
        self.predictor=SimpleNamespace(states={});self.publisher=Mock()
        self.agent=ControlAgent.__new__(ControlAgent);self.agent.engine=self.engine;self.agent.predictor=self.predictor;self.agent.publisher=self.publisher;self.agent.state_type=FakeV5;self.agent.seed_builder=make_v5_seed;self.agent.run_id=uuid.uuid4();self.agent.flight_prefix="";self.agent._put=Mock()
    def test_add_long_flight_builds_matching_seed_and_is_idempotent(self):
        cid=str(uuid.uuid4()); data={"origin":"VIDP","destination":"EGLL","airline":"AI","flightNumber":"AI123","departureInMinutes":10}
        self.agent._new_flight(cid,data);self.agent._new_flight(cid,data)
        self.assertEqual(self.publisher.provision.call_count,1)
        added=next(f for f in self.engine.flights.values() if f.flight_number=="AI123")
        state=self.engine.states[added.flight_id]
        self.assertEqual(state.history.iloc[0]["timestamp_utc"],added.actual_departure)
        self.assertEqual(added.destination,"EGLL");self.assertIn(added.flight_id,self.predictor.states)
    def test_delay_regenerates_aligned_seed_after_atomic_db_update(self):
        f=self.flight;old=f.actual_departure
        self.agent._changes(str(uuid.uuid4()),"delay_flight",{"flightId":f.flight_id,"delayMinutes":30})
        updated=self.engine.flights[f.flight_id]
        self.assertEqual(updated.actual_departure,old+timedelta(minutes=30))
        self.assertEqual(self.engine.states[f.flight_id].history.iloc[0]["timestamp_utc"],updated.actual_departure)
        self.assertEqual(self.agent._put.call_count,1)
    def test_db_failure_leaves_in_memory_flight_unchanged(self):
        self.agent._put.side_effect=RuntimeError("database unavailable")
        with self.assertRaises(RuntimeError): self.agent._changes(str(uuid.uuid4()),"delay_flight",{"flightId":self.flight.flight_id,"delayMinutes":10})
        self.assertIs(self.engine.flights[self.flight.flight_id],self.flight)
    def test_rejects_changing_airborne_flight(self):
        self.engine.now=self.flight.actual_departure
        with self.assertRaises(RejectedCommand):self.agent._changes(str(uuid.uuid4()),"cancel_flight",{"flightId":self.flight.flight_id})
    def test_weather_delays_only_future_departures_in_window(self):
        self.agent._changes(str(uuid.uuid4()),"airport_weather",{"airport":self.flight.origin,"weather":"FOG","delayMinutes":20,"windowMinutes":60})
        self.assertEqual(self.engine.flights[self.flight.flight_id].delay_minutes,20)
    def test_invalid_route_is_rejected_without_mutation(self):
        with self.assertRaises(RejectedCommand):self.agent._new_flight(str(uuid.uuid4()),{"origin":"BAD","destination":"EGLL","airline":"AI","flightNumber":"AI123","departureInMinutes":10})
        self.publisher.provision.assert_not_called()

    def test_added_same_route_waits_for_existing_arrival(self):
        f=self.flight
        data={"origin":f.origin,"destination":f.destination,"airline":"AI","flightNumber":"AI777","departureInMinutes":25}
        self.agent._new_flight(str(uuid.uuid4()),data)
        added=next(x for x in self.engine.flights.values() if x.flight_number=="AI777")
        self.assertGreaterEqual(added.actual_departure,f.actual_arrival)
        self.assertEqual(self.engine.states[added.flight_id].history.iloc[0]["timestamp_utc"],added.actual_departure)
    def test_delayed_flight_waits_for_already_booked_route_slot(self):
        from dataclasses import replace
        f=self.flight
        other=replace(f,flight_id="BOOKED",aircraft_id="OTHER",actual_departure=f.actual_arrival,actual_arrival=f.actual_arrival+(f.actual_arrival-f.actual_departure))
        self.engine.flights[other.flight_id]=other
        self.agent._changes(str(uuid.uuid4()),"delay_flight",{"flightId":f.flight_id,"delayMinutes":30})
        changed=self.engine.flights[f.flight_id]
        self.assertGreaterEqual(changed.actual_departure,other.actual_arrival)
        self.assertEqual(self.engine.flights[other.flight_id],other)

    def test_rejects_flight_between_two_overseas_airports(self):
        with self.assertRaisesRegex(RejectedCommand,"start or end in India"):
            self.agent._new_flight(str(uuid.uuid4()),{"origin":"OMDB","destination":"EGLL","airline":"AI","flightNumber":"AI777","departureInMinutes":10})
        self.publisher.provision.assert_not_called()
