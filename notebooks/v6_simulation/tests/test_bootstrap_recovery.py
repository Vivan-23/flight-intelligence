import unittest
from unittest.mock import patch
from datetime import timedelta
from v6_simulation.scheduler import build_base_week
from v6_simulation.bootstrap_recovery import build_snapshot
from v5_seed_builder import make_v5_seed
from v6_simulation.engine import _utc
SIG={'week':1,'start_date':'2026-09-07','seed':42,'traffic_multiplier':1,'flights':None,'notebook':None,'tabpfn_interval':75,'version':1}
class BootstrapTests(unittest.TestCase):
 def setUp(self):
  self.flight=build_base_week()[0];self.seed=make_v5_seed(self.flight,seed=43)
  self.cutoff=_utc(self.seed.iloc[-1]['timestamp_utc'])+timedelta(seconds=40)
  fid='run-'+self.flight.flight_id
  items=[]
  for i in range(30):
   t=self.cutoff-timedelta(seconds=(29-i)*10);row=self.seed.iloc[min(29,max(0,i))]
   items.append(dict(timestamp_utc=t.isoformat(),latitude=float(row.latitude),longitude=float(row.longitude),altitude_ft=float(row.altitude_ft),ground_speed_kt=float(row.ground_speed_kt),vertical_rate_fpm=float(row.vertical_rate_fpm),track_deg=float(row.track_deg),acceleration_kt_per_sec=float(row.acceleration_kt_per_sec),turn_rate_deg_per_sec=float(row.turn_rate_deg_per_sec),phase='enroute'))
  f=self.flight
  self.data={'prefix':'run','run_id':'some-uuid','timestamp':self.cutoff.isoformat(),'flights':[dict(flight_id=fid,origin=f.origin,destination=f.destination,status='SCHEDULED',departure=f.actual_departure.isoformat(),arrival=f.actual_arrival.isoformat(),delay=0)],'states':{fid:items[-1]},'history':{fid:items}}
  self.sim={'weeks':[[f]]}
 def test_rebuilds_rolling_window_and_forces_cache_refresh(self):
  with patch('v6_simulation.bootstrap_recovery.build_seven_weeks',return_value=self.sim): snap=build_snapshot(self.data,SIG)
  state=snap['states'][self.data['flights'][0]['flight_id']]
  self.assertEqual(state['now'],self.cutoff);self.assertEqual(state['v5']['step'],4)
  self.assertIsNone(state['v5']['tabpfn_cache']['prediction']);self.assertEqual(state['v5']['window'].shape,(30,9))
 def test_rejects_missing_or_unsynchronized_points(self):
  fid=self.data['flights'][0]['flight_id'];self.data['history'][fid]=self.data['history'][fid][1:]
  with patch('v6_simulation.bootstrap_recovery.build_seven_weeks',return_value=self.sim):
   with self.assertRaisesRegex(ValueError,'30-point'):build_snapshot(self.data,SIG)
