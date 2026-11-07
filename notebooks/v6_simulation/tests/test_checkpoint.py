from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
import numpy as np
from v6_simulation.checkpoint import capture, load, restore, save_atomic
from v6_simulation.scheduler import build_base_week
from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
from v5_seed_builder import make_v5_seed
from test_scheduled_engine import fixed_predictor

class CheckpointTests(unittest.TestCase):
 def test_roundtrip_preserves_world_and_v5_state(self):
  f=build_base_week()[0];seed=make_v5_seed(f,seed=42)
  engine=ScheduledRealtimeEngine([f],{f.flight_id:seed},fixed_predictor,start_time=f.actual_departure)
  for _ in range(31): engine.step()
  v=SimpleNamespace(window=np.arange(360,dtype=np.float32).reshape(40,9),timestamp=engine.now,step=17,reached=False,tabpfn_cache={'last_step':15,'prediction':np.array([1.,2.])},last_output={'phase':'enroute'})
  predictor=SimpleNamespace(states={f.flight_id:v})
  data=capture(engine,predictor,prefix='run1',signature={'seed':42})
  with TemporaryDirectory() as folder:
   path=Path(folder)/'state.pkl';save_atomic(path,data);saved=load(path,{'seed':42})
   engine.now-=timedelta(hours=1);engine.tick_number=0;v.step=0;v.window[:]=0
   restore(engine,predictor,saved)
   self.assertEqual(engine.tick_number,31);self.assertEqual(v.step,17)
   self.assertEqual(v.window.shape,(30,9));self.assertEqual(v.window[-1,-1],359)
   self.assertEqual(v.tabpfn_cache['last_step'],15)
   with self.assertRaises(ValueError):load(path,{'seed':43})
 def test_wrong_flight_set_is_rejected(self):
  with self.assertRaises(ValueError):restore(SimpleNamespace(flights={'x':1}),SimpleNamespace(),{'states':{'y':1}})

 def test_failed_replace_preserves_previous_checkpoint(self):
  from unittest.mock import patch
  with TemporaryDirectory() as folder:
   path=Path(folder)/'state.pkl'
   data={'version':1,'prefix':'r','signature':{},'states':{'f':1}}
   save_atomic(path,data)
   with patch('v6_simulation.checkpoint.os.replace',side_effect=OSError('disk failure')):
    with self.assertRaises(OSError): save_atomic(path,dict(data,prefix='new'))
   self.assertEqual(load(path,{})['prefix'],'r')
   self.assertEqual([p.name for p in Path(folder).iterdir()],['state.pkl'])

 def test_restored_engine_continues_at_next_tick_without_reset(self):
  f=build_base_week()[0]; seed=make_v5_seed(f,seed=42)
  old=ScheduledRealtimeEngine([f],{f.flight_id:seed},fixed_predictor,start_time=f.actual_departure)
  for _ in range(31): old.step()
  def make_v5():
   return SimpleNamespace(window=np.ones((30,9),dtype=np.float32),timestamp=old.now,step=2,reached=False,tabpfn_cache={'last_step':1,'prediction':None},last_output=None)
  predictor=SimpleNamespace(states={f.flight_id:make_v5()})
  snap=capture(old,predictor,prefix='run',signature={'seed':42})
  expected=old.step()
  new=ScheduledRealtimeEngine([f],{f.flight_id:seed},fixed_predictor,start_time=f.actual_departure)
  restored=SimpleNamespace(states={f.flight_id:make_v5()})
  restore(new,restored,snap); actual=new.step()
  self.assertEqual(actual['timestamp'],expected['timestamp'])
  self.assertEqual(actual['tick'],expected['tick'])
  self.assertAlmostEqual(actual['flights'][0]['state']['latitude'],expected['flights'][0]['state']['latitude'])
