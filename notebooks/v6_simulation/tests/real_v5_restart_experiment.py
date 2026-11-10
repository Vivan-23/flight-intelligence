"""Run phase save then phase restore in separate Python processes.
Uses the real V5 notebook with a reduced TabPFN sample and CPU only.
Never connects to the database or queue.
"""
import json
import sys
from datetime import timedelta
from pathlib import Path
import nbformat
from run_v6 import load_v5_generator
from v5_seed_builder import make_v5_seed
from v6_simulation.scheduler import build_base_week
from v6_simulation.config import AIRPORTS
from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
from v6_simulation.v5_realtime_adapter import V5RealtimePredictor
from v6_simulation.checkpoint import capture,save_atomic,load,restore

phase,folder=sys.argv[1],Path(sys.argv[2]);folder.mkdir(exist_ok=True,parents=True)
nb=nbformat.read('/app/notebooks/trajectory_generation_v5_realtime_live.ipynb',as_version=4)
changed=0
for cell in nb.cells:
 if cell.cell_type=='code' and 'TABPFN_MAX_SAMPLES = 5000' in cell.source:
  cell.source=cell.source.replace('TABPFN_MAX_SAMPLES = 5000','TABPFN_MAX_SAMPLES = 200');changed+=1
assert changed==1
temp=folder/'v5_experiment.ipynb';nbformat.write(nb,temp)
print('PHASE',phase,'CPU, 200 training samples, separate process',flush=True)
_,ns=load_v5_generator(temp,include_realtime=True)
f=build_base_week()[0];seed=make_v5_seed(f,seed=42);airport=AIRPORTS[f.destination]
v5=ns['RealTimeFlightState'](f.flight_id,seed,airport.lat,airport.lon)
predictor=V5RealtimePredictor({f.flight_id:v5},ns['realtime_update_flight'],step_seconds=10)
engine=ScheduledRealtimeEngine([f],{f.flight_id:seed},predictor,start_time=f.actual_departure-timedelta(seconds=10))
checkpoint=folder/'checkpoint.pkl';expected_path=folder/'expected.json'
if phase=='save':
 for _ in range(31):engine.step()
 assert v5.step==1 and v5.tabpfn_cache['last_step'] is not None
 save_atomic(checkpoint,capture(engine,predictor,prefix='test',signature={'sample':200}))
elif phase=='restore':
 restore(engine,predictor,load(checkpoint,{'sample':200}))
 assert v5.step==1 and v5.tabpfn_cache['last_step'] is not None
else:raise ValueError('phase')
# Step 26 forces fresh TabPFN inference after the saved cache expires.
for _ in range(25):snapshot=engine.step()
state=snapshot['flights'][0]['state']; keys=['latitude','longitude','altitude_ft','ground_speed_kt','vertical_rate_fpm','track_deg']
result={'timestamp':snapshot['timestamp'],'step':v5.step,'cache_step':v5.tabpfn_cache['last_step'],'values':{k:float(state[k]) for k in keys}}
assert result['step']==26 and result['cache_step']==26,result
if phase=='save':expected_path.write_text(json.dumps(result));print('SAVED EXPECTED',result,flush=True)
else:
 expected=json.loads(expected_path.read_text());diff={k:abs(result['values'][k]-expected['values'][k]) for k in keys}
 assert result['timestamp']==expected['timestamp'] and result['cache_step']==expected['cache_step']
 assert max(diff.values())<1e-5,diff
 print('REAL PROCESS RESTART AND FRESH TABPFN PASSED',diff,flush=True)
