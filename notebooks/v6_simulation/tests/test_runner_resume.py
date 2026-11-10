from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
from v6_simulation.checkpoint import save_atomic
import run_v6

def args():
 return SimpleNamespace(week=2,start_date='2026-12-07',seed=42,traffic_multiplier=4,flights=None,v5_notebook=None,tabpfn_interval=75,run_prefix='AUTO',realtime_ticks=1)
class RunnerResumeTests(unittest.TestCase):
 def test_uses_saved_run_and_preserves_control_flights(self):
  a=args();sig={'version':1,'week':2,'start_date':a.start_date,'seed':42,'traffic_multiplier':4,'flights':None,'notebook':None,'tabpfn_interval':75}
  f=SimpleNamespace(flight_id='persist-CTRL-1',status='SCHEDULED')
  base=SimpleNamespace(flight_id='base',base_flight_id='base',status='SCHEDULED')
  sim={'weeks':[[],[base]],'events':[[],[]],'reports':[None,SimpleNamespace(stats={'cancelled':0})]}
  with TemporaryDirectory() as d:
   cp=Path(d)/'checkpoint';save_atomic(cp,{'version':1,'prefix':'persist','signature':sig,'run_id':'test','states':{'x':1},'flights':[f]})
   with patch.dict('os.environ',{'FLIGHT_CHECKPOINT_PATH':str(cp),'FLIGHT_CHECKPOINT_REQUIRED':'1'}),patch.object(run_v6,'import_v6',return_value=(lambda **_:sim,None,None)),patch.object(run_v6,'find_v5_notebook',return_value=Path('fake')),patch.object(run_v6,'load_v5_generator',return_value=(None,{})),patch.object(run_v6,'run_scheduled_realtime',return_value='resumed') as run:
    self.assertEqual(run_v6.run(a),'resumed');self.assertEqual(a.run_prefix,'persist');self.assertEqual(run.call_args.args[1][0].flight_id,'persist-CTRL-1')
 def test_missing_required_checkpoint_does_not_start_over(self):
  with TemporaryDirectory() as d:
   a=args();sim={'weeks':[[],[]],'events':[[],[]],'reports':[None,SimpleNamespace(stats={'cancelled':0})]}
   with patch.dict('os.environ',{'FLIGHT_CHECKPOINT_PATH':str(Path(d)/'missing'),'FLIGHT_CHECKPOINT_REQUIRED':'1'}),patch.object(run_v6,'import_v6',return_value=(lambda **_:sim,None,None)):
    with self.assertRaisesRegex(RuntimeError,'refusing to start a fresh run'):run_v6.run(a)
