"""Disposable CPU experiment with the actual V5 notebook and smaller training sample.
This does not publish messages or write the live database.
"""
import copy
import math
import os
import tempfile
from datetime import timedelta
from pathlib import Path
import nbformat
import numpy as np
from run_v6 import load_v5_generator
from v5_seed_builder import make_v5_seed
from v6_simulation.scheduler import build_base_week
from v6_simulation.config import AIRPORTS
from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
from v6_simulation.v5_realtime_adapter import V5RealtimePredictor
from v6_simulation.checkpoint import capture,save_atomic,load,restore

source=Path('/app/notebooks/trajectory_generation_v5_realtime_live.ipynb')
nb=nbformat.read(source,as_version=4)
changed=0
for cell in nb.cells:
 if cell.cell_type=='code' and 'TABPFN_MAX_SAMPLES = 5000' in cell.source:
  cell.source=cell.source.replace('TABPFN_MAX_SAMPLES = 5000','TABPFN_MAX_SAMPLES = 200');changed+=1
assert changed==1, 'Sample override was not applied exactly once'
with tempfile.TemporaryDirectory() as folder:
 temp=Path(folder)/'v5_experiment.ipynb';nbformat.write(nb,temp)
 print('EXPERIMENT: V5 notebook, CPU, TabPFN training sample capped at 200; no database writes',flush=True)
 _,ns=load_v5_generator(temp,include_realtime=True)
 f=build_base_week()[0];seed=make_v5_seed(f,seed=42);airport=AIRPORTS[f.destination]
 def world():
  v5=ns['RealTimeFlightState'](f.flight_id,seed,airport.lat,airport.lon)
  predictor=V5RealtimePredictor({f.flight_id:v5},ns['realtime_update_flight'],step_seconds=10)
  engine=ScheduledRealtimeEngine([f],{f.flight_id:seed},predictor,start_time=f.actual_departure-timedelta(seconds=10))
  return engine,predictor
 engine,predictor=world()
 for _ in range(31): engine.step()
 state=predictor.states[f.flight_id]
 assert state.step==1 and state.tabpfn_cache['last_step'] is not None
 path=Path(folder)/'checkpoint.pkl';save_atomic(path,capture(engine,predictor,prefix='test',signature={'sample':200}))
 expected=engine.step();resumed,rp=world();restore(resumed,rp,load(path,{'sample':200}));actual=resumed.step()
 a=actual['flights'][0]['state'];b=expected['flights'][0]['state']
 keys=['latitude','longitude','altitude_ft','ground_speed_kt','vertical_rate_fpm','track_deg']
 differences={key:abs(float(a[key])-float(b[key])) for key in keys}
 assert actual['timestamp']==expected['timestamp']
 assert max(differences.values()) < 1e-5, differences
 assert rp.states[f.flight_id].step==predictor.states[f.flight_id].step
 print('REAL V5 RESTORE PASSED: tick',actual['tick'],'timestamp',actual['timestamp'],'max differences',differences,'cache step',rp.states[f.flight_id].tabpfn_cache['last_step'],flush=True)
