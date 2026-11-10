"""Kill worker after DB command commit, restore the checkpoint and redeliver."""
import subprocess,sys,tempfile,time,uuid
from pathlib import Path
import requests
from v6_simulation.checkpoint import load
from worker_restart_e2e import BASE,SIG
script=str(Path(__file__).with_name('worker_restart_e2e.py'))
with tempfile.TemporaryDirectory() as d:
 cp=Path(d)/'checkpoint.pkl';prefix='ic'+uuid.uuid4().hex[:8]
 proc=subprocess.Popen([sys.executable,script,'child',str(cp),'command_crash',prefix])
 try:
  for _ in range(120):
   if proc.poll() is not None:raise RuntimeError('worker exited before registration')
   try:
    state=requests.get(BASE+'/api/simulation-control/status',timeout=1).json()
    if state.get('online') and state.get('flightPrefix')==prefix:break
   except requests.RequestException:pass
   time.sleep(.1)
  else:raise RuntimeError('worker not registered')
  r=requests.post(BASE+'/api/simulation-control/commands',json={'kind':'add_flight','payload':{'origin':'VIDP','destination':'EGLL','airline':'AI','flightNumber':'AI9002','departureInMinutes':30}},timeout=10);r.raise_for_status();add_id=r.json()['id']
  for _ in range(120):
   if cp.exists():
    saved=load(cp,SIG);added=next((f for f in saved['flights'] if f.flight_number=='AI9002'),None)
    if added:break
   time.sleep(.1)
  else:raise RuntimeError('added flight not checkpointed')
  r=requests.post(BASE+'/api/simulation-control/commands',json={'kind':'delay_flight','payload':{'flightId':added.flight_id,'delayMinutes':10}},timeout=10);r.raise_for_status();delay_id=r.json()['id']
  assert proc.wait(timeout=50)==77
  records=requests.get(BASE+'/api/simulation-control/commands',timeout=10).json();assert next(x for x in records if x['id']==delay_id)['status']=='APPLIED'
  saved=load(cp,SIG);assert next(f for f in saved['flights'] if f.flight_id==added.flight_id).delay_minutes==0
  assert subprocess.run([sys.executable,script,'child',str(cp),'resume',prefix],timeout=100).returncode==0
  restored=load(cp,SIG);assert next(f for f in restored['flights'] if f.flight_id==added.flight_id).delay_minutes==10
  events=requests.get(BASE+'/api/flight-events/flight/'+added.flight_id,timeout=10).json();assert len(events)==1,events
  print('PASS: worker process killed after database commit; resumed and recovered delay exactly once',flush=True)
 finally:
  if proc.poll() is None:proc.kill();proc.wait()
