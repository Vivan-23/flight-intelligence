"""Disposable integration test with two worker processes and a shared checkpoint."""
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd
import requests
from run_v6 import run_scheduled_realtime
from v5_seed_builder import make_v5_seed
from v6_simulation.scheduler import build_base_week
from v6_simulation.checkpoint import load
BASE='http://api:8080';RABBIT='amqp://flighttest:flighttest@rabbitmq:5672/%2F'; SIG={'case':'isolated-e2e-v1'}
class FakeV5:
 def __init__(self,fid,seed,lat,lon):
  self.flight_id=fid;self.destination_lat=lat;self.destination_lon=lon
  self.window=seed[['latitude','longitude','altitude_ft','ground_speed_kt','vertical_rate_fpm','acceleration_kt_per_sec','turn_rate_deg_per_sec','track_sin','track_cos']].to_numpy(dtype=np.float32)
  self.timestamp=seed.iloc[-1]['timestamp_utc'];self.step=0;self.reached=False;self.tabpfn_cache={'last_step':None,'prediction':None};self.last_output=None
def update(s,step_seconds):
 s.step+=1;s.timestamp+=pd.Timedelta(seconds=step_seconds);v=s.window[-1].copy();v[0]+=.001;s.window=np.vstack([s.window,v]);s.tabpfn_cache={'last_step':s.step,'prediction':np.array([s.step])}
 s.last_output=dict(trajectory_id=s.flight_id,timestamp_utc=s.timestamp,latitude=float(v[0]),longitude=float(v[1]),altitude_ft=float(v[2]),ground_speed_kt=float(v[3]),vertical_rate_fpm=float(v[4]),acceleration_kt_per_sec=float(v[5]),turn_rate_deg_per_sec=float(v[6]),track_sin=float(v[7]),track_cos=float(v[8]),phase='enroute',dt_sec=step_seconds)
 return s.last_output,{}
def child(path,phase,prefix):
 if phase=="command_crash":
  from v6_simulation.control_agent import ControlAgent
  original=ControlAgent._put
  def crash_after_commit(self,path,body):
   original(self,path,body)
   if path.endswith("/apply-changes"):os._exit(77)
  ControlAgent._put=crash_after_commit
 cp=Path(path);resumed=load(cp,SIG) if phase=='resume' else None
 flights=resumed['flights'] if resumed else [build_base_week('2030-01-07')[0]]
 if not resumed:
  flights[0].flight_id=prefix+'-INITIAL';flights[0].base_flight_id=flights[0].flight_id
 args=SimpleNamespace(seed=42,backend_url=BASE,rabbitmq_url=RABBIT,run_prefix=prefix,realtime_ticks=0 if not resumed else 3,wall_tick_seconds=.1,_resume_checkpoint=resumed,_checkpoint_path=str(cp),_checkpoint_signature=SIG)
 ns={'RealTimeFlightState':FakeV5,'realtime_update_flight':update,'airport_coordinates':lambda _:None}
 result=run_scheduled_realtime(args,flights,make_v5_seed,ns,catalogue=flights,weekly_events=[])
 print('WORKER_RESULT',result,flush=True)
def main():
 with tempfile.TemporaryDirectory() as folder:
  cp=Path(folder)/'checkpoint.pkl';prefix='it'+uuid.uuid4().hex[:8]
  proc=subprocess.Popen([sys.executable,__file__,'child',str(cp),'initial',prefix])
  try:
   for _ in range(120):
    if proc.poll() is not None:raise RuntimeError('initial worker exited too early')
    try:
     status=requests.get(BASE+'/api/simulation-control/status',timeout=1).json()
     if status.get('online') and status.get('flightPrefix')==prefix:break
    except requests.RequestException:pass
    time.sleep(.1)
   else:raise RuntimeError('worker did not register')
   response=requests.post(BASE+'/api/simulation-control/commands',json={'kind':'add_flight','payload':{'origin':'VIDP','destination':'EGLL','airline':'AI','flightNumber':'AI9001','departureInMinutes':1}},timeout=10);response.raise_for_status();command=response.json()['id']
   for _ in range(400):
    if proc.poll() is not None:raise RuntimeError('worker exited before crash test')
    try:
     candidate=load(cp,SIG)
     if candidate['tick']>=33 and any(f.flight_number=='AI9001' for f in candidate['flights']):break
    except (FileNotFoundError,EOFError):pass
    time.sleep(.1)
   else:raise RuntimeError('worker did not reach the checkpoint target')
   proc.kill();proc.wait(timeout=10)
   saved=load(cp,SIG);runid=saved['run_id'];tick=saved['tick'];now=saved['now']
   added=[f for f in saved['flights'] if f.flight_number=='AI9001'];assert len(added)==1
   commands=requests.get(BASE+'/api/simulation-control/commands',timeout=10).json();assert next(c for c in commands if c['id']==command)['status']=='APPLIED'
   assert subprocess.run([sys.executable,__file__,'child',str(cp),'resume',prefix],timeout=100).returncode==0
   restored=load(cp,SIG)
   assert restored['run_id']==runid and restored['prefix']==prefix and restored['tick']==tick+3 and restored['now']>now
   assert len([f for f in restored['flights'] if f.flight_number=='AI9001'])==1
   print('PASS: forced process kill restored run, clock, state, queued publication and added flight',flush=True)
  finally:
   if proc.poll() is None:proc.kill();proc.wait()
if __name__=='__main__':
 if len(sys.argv)>1:child(*sys.argv[2:])
 else:main()
