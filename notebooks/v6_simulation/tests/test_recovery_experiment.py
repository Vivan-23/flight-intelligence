"""Isolated crash/replay experiment; not connected to the live worker."""
from datetime import timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
import json
import unittest
from unittest.mock import Mock
import numpy as np
import pandas as pd
from v5_seed_builder import make_v5_seed
from v6_simulation.checkpoint import capture, save_atomic, load, restore
from v6_simulation.engine import _utc
from v6_simulation.rabbitmq_publisher import RabbitMQPublisher
from v6_simulation.scheduler import build_base_week
from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
from v6_simulation.v5_realtime_adapter import V5RealtimePredictor

class FakeState:
 def __init__(self,fid,seed):
  self.flight_id=fid; self.window=seed[['latitude','longitude','altitude_ft','ground_speed_kt','vertical_rate_fpm','acceleration_kt_per_sec','turn_rate_deg_per_sec','track_sin','track_cos']].to_numpy(dtype='float32'); self.timestamp=seed.iloc[-1]['timestamp_utc']; self.step=0; self.reached=False; self.tabpfn_cache={'last_step':None,'prediction':None}; self.last_output=None

def update(state,step_seconds):
 state.step+=1; state.timestamp+=pd.Timedelta(seconds=step_seconds); v=state.window[-1].copy();v[0]+=0.001;state.window=np.vstack([state.window,v]);state.tabpfn_cache={'last_step':state.step,'prediction':np.array([state.step])}
 state.last_output=dict(trajectory_id=state.flight_id,timestamp_utc=state.timestamp,latitude=float(v[0]),longitude=float(v[1]),altitude_ft=float(v[2]),ground_speed_kt=float(v[3]),vertical_rate_fpm=float(v[4]),acceleration_kt_per_sec=float(v[5]),turn_rate_deg_per_sec=float(v[6]),track_sin=float(v[7]),track_cos=float(v[8]),phase='enroute',dt_sec=step_seconds)
 return state.last_output,{}

def make_world():
 f=build_base_week()[0];seed=make_v5_seed(f,seed=42); p=V5RealtimePredictor({f.flight_id:FakeState(f.flight_id,seed)},update,step_seconds=10)
 engine=ScheduledRealtimeEngine([f],{f.flight_id:seed},p,start_time=f.actual_departure-timedelta(seconds=10))
 return f,engine,p

class RecoveryExperiment(unittest.TestCase):
 def test_restart_replays_same_event_then_continues_without_diverging(self):
  f,baseline,bp=make_world(); _,interrupted,ip=make_world()
  for _ in range(33):
   baseline.step(); interrupted.step()
  checkpoint_tick=interrupted.step();baseline_tick=baseline.step()
  with TemporaryDirectory() as folder:
   path=Path(folder)/'checkpoint.pkl';snapshot=capture(interrupted,ip,prefix='test',signature={'seed':42},pending_snapshot=checkpoint_tick);save_atomic(path,snapshot)
   publisher=RabbitMQPublisher('amqp://unused');channel=Mock();publisher._channel=Mock(return_value=channel)
   publisher.publish_snapshot(checkpoint_tick)
   saved=load(path,{'seed':42});_,resumed,rp=make_world();restore(resumed,rp,saved)
   publisher.publish_snapshot(saved['pending_snapshot'])
   events=[json.loads(call.kwargs['body']) for call in channel.basic_publish.call_args_list]
   self.assertEqual(events[0]['eventId'],events[1]['eventId'])
   self.assertEqual(events[0]['data'],events[1]['data'])
   self.assertEqual(checkpoint_tick['timestamp'],baseline_tick['timestamp'])
   actual=resumed.step();expected=baseline.step()
   self.assertEqual(actual['timestamp'],expected['timestamp'])
   self.assertEqual(actual['flights'][0]['state'],expected['flights'][0]['state'])
   self.assertEqual(rp.states[f.flight_id].step,bp.states[f.flight_id].step)
   self.assertEqual(rp.states[f.flight_id].tabpfn_cache['last_step'],bp.states[f.flight_id].tabpfn_cache['last_step'])
