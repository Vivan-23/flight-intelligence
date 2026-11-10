"""One-time, approximate migration of a pre-checkpoint run from PostgreSQL.

Telemetry is rounded in the database; TabPFN caches and random state were not
stored and are regenerated. Refuse migration if a complete consistent tick or
required rolling history cannot be established.
"""
from __future__ import annotations
from dataclasses import replace
from datetime import timedelta
import hashlib
import math
from types import SimpleNamespace
import numpy as np
import pandas as pd
from .config import AIRPORTS, V6Config, _haversine
from .engine import _utc
from .simulation import build_seven_weeks
from .schemas import FlightInstance
from .scheduled_engine import ScheduledRealtimeEngine
from .checkpoint import capture
from v5_seed_builder import make_v5_seed

FEATURES=['latitude','longitude','altitude_ft','ground_speed_kt','vertical_rate_fpm','acceleration_kt_per_sec','turn_rate_deg_per_sec','track_sin','track_cos']

def build_snapshot(data,signature):
 prefix=data['prefix'];run_id=data['run_id']; cutoff=_utc(data['timestamp'])
 sim=build_seven_weeks(start_date=signature['start_date'],seed=signature['seed'],config=V6Config(seed=signature['seed'],traffic_multiplier=signature['traffic_multiplier']))
 original=sim['weeks'][signature['week']-1]
 for f in original:
  f.flight_id=prefix+'-'+f.flight_id;f.base_flight_id=prefix+'-'+f.base_flight_id
 # Original realtime seeds were numbered only across non-cancelled flights.
 seed_numbers={f.flight_id:signature['seed']+i for i,f in enumerate([f for f in original if f.status!='CANCELLED'],1)}
 originals={f.flight_id:f for f in original}
 flights=[];histories={};v5_states={}
 for record in data['flights']:
  if record['status']=='CANCELLED':continue
  fid=record['flight_id'];origin=record['origin'];destination=record['destination']
  if origin not in AIRPORTS or destination not in AIRPORTS:raise ValueError('Unsupported airport for '+fid)
  original=originals.get(fid)
  if original:
   updated=replace(original,actual_departure=_utc(record['departure']),actual_arrival=_utc(record['arrival']),status=record['status'],delay_minutes=int(record['delay']))
   changed=(updated.actual_departure!=original.actual_departure or updated.actual_arrival!=original.actual_arrival)
  else:
   distance=_haversine(AIRPORTS[origin],AIRPORTS[destination])
   updated=FlightInstance(flight_id=fid,base_flight_id=fid,week=signature['week'],day_of_week=_utc(record['departure']).isoweekday(),origin=origin,destination=destination,scheduled_departure=_utc(record['scheduled_departure']),scheduled_arrival=_utc(record['scheduled_arrival']),actual_departure=_utc(record['departure']),actual_arrival=_utc(record['arrival']),status=record['status'],airline=record['airline'],flight_number=record['flight_number'],aircraft_id='',aircraft_model='GENERIC',distance_km=distance,route_id='CONTROL',delay_minutes=int(record['delay']),extra_flight=True)
   changed=True
  number=int.from_bytes(hashlib.sha256(fid.encode()).digest()[:4],'big') if changed else seed_numbers[fid]
  seed=make_v5_seed(updated,seed=number)
  flights.append(updated);histories[fid]=seed
  v5_states[fid]=SimpleNamespace(window=seed[FEATURES].to_numpy(dtype=np.float32,copy=True),timestamp=seed.iloc[-1]['timestamp_utc'],step=0,reached=False,tabpfn_cache={'last_step':None,'prediction':None},last_output=None)
 engine=ScheduledRealtimeEngine(flights,histories,lambda *_:None,start_time=cutoff,simulation_step_seconds=10)
 latest=data['states'];windows=data['history'];completed=set()
 for flight in flights:
  fid=flight.flight_id;dep=_utc(flight.actual_departure);arr=_utc(flight.actual_arrival)
  if not dep<=cutoff<arr:continue
  point=latest.get(fid)
  if point is None:raise ValueError('Missing latest state for active flight '+fid)
  stamp=_utc(point['timestamp_utc'])
  if stamp!=cutoff:
   dest=AIRPORTS[flight.destination]
   from .config import Airport
   pos=Airport('', '',float(point['latitude']),float(point['longitude']))
   reached=(_haversine(pos,dest)<=2 and float(point['altitude_ft'])<=1500 and 120<=float(point['ground_speed_kt'])<=180 and abs(float(point['vertical_rate_fpm']))<=500)
   if stamp<cutoff and reached:completed.add(fid);continue
   raise ValueError('Latest active positions are not synchronized for '+fid)
  seed_end=_utc(histories[fid].iloc[-1]['timestamp_utc'])
  if cutoff<=seed_end:continue
  records=windows.get(fid,[])
  if len(records)!=30:raise ValueError('A full 30-point recovery window is missing for '+fid)
  times=[_utc(p['timestamp_utc']) for p in records]
  if times[-1]!=cutoff or any((b-a)!=timedelta(seconds=10) for a,b in zip(times,times[1:])):raise ValueError('Recovery window is not contiguous for '+fid)
  rows=[]
  for item in records:
   required=['latitude','longitude','altitude_ft','ground_speed_kt','vertical_rate_fpm','acceleration_kt_per_sec','turn_rate_deg_per_sec','track_deg']
   if any(item.get(k) is None for k in required):raise ValueError('Incomplete telemetry for '+fid)
   track=float(item['track_deg']);row={k:float(item[k]) for k in required};row.update({'trajectory_id':fid,'timestamp_utc':_utc(item['timestamp_utc']),'destination_icao':flight.destination,'phase':item.get('phase','enroute').lower(),'track_sin':math.sin(math.radians(track)),'track_cos':math.cos(math.radians(track))});rows.append(row)
  history=pd.DataFrame(rows);engine.states[fid].history=history;engine.states[fid].now=cutoff
  v5=v5_states[fid];v5.window=history[FEATURES].to_numpy(dtype=np.float32,copy=True);v5.timestamp=pd.Timestamp(cutoff);v5.step=int((cutoff-seed_end).total_seconds()/10)
 engine.completed=completed
 predictor=SimpleNamespace(states=v5_states)
 return capture(engine,predictor,prefix=prefix,signature=signature,run_id=run_id)
