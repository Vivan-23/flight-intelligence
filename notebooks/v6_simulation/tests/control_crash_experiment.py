"""Demonstrate crash window using a disposable broker/database/API only."""
from datetime import timedelta
from types import SimpleNamespace
import uuid
import time
import pika
import requests
from v5_seed_builder import make_v5_seed
from v6_simulation.scheduler import build_base_week
from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
from v6_simulation.backend_publisher import BackendPublisher
from v6_simulation.control_agent import ControlAgent, RecoveryBlocked
BASE='http://api:8080'; RABBIT='amqp://flighttest:flighttest@rabbitmq:5672/%2F'
class FakeV5:
 def __init__(self,fid,seed,lat,lon):self.fid=fid
flight=build_base_week('2030-01-07')[0]
flight.flight_id='CRASH-'+uuid.uuid4().hex[:12];flight.base_flight_id=flight.flight_id
seed=make_v5_seed(flight,seed=42)
predictor=SimpleNamespace(states={flight.flight_id:FakeV5(flight.flight_id,seed,0,0)})
engine=ScheduledRealtimeEngine([flight],{flight.flight_id:seed},predictor,start_time=flight.actual_departure-timedelta(minutes=20))
publisher=BackendPublisher(BASE);publisher.wait_until_ready();publisher.provision([flight])
agent=ControlAgent(RABBIT,BASE,engine,predictor,publisher,FakeV5,make_v5_seed,[])
try:
 response=requests.post(BASE+'/api/simulation-control/commands',json={'kind':'delay_flight','payload':{'flightId':flight.flight_id,'delayMinutes':10}},timeout=10);response.raise_for_status();cid=response.json()['id']
 original_put=agent._put
 def interrupted(path,body):
  original_put(path,body)
  if path.endswith('/apply-changes'):raise RuntimeError('simulated crash after DB commit')
 agent._put=interrupted
 try:agent.poll()
 except RecoveryBlocked:pass
 else:raise AssertionError("worker must stop after an unresolved commit")
 stored=requests.get(BASE+'/api/flights/'+flight.flight_id,timeout=10).json()
 records=requests.get(BASE+'/api/simulation-control/commands',timeout=10).json();record=next(x for x in records if x['id']==cid)
 assert stored['delayMinutes']==10 and engine.flights[flight.flight_id].delay_minutes==0 and record['status']=='APPLIED',(stored,record)
 print("RECOVERY ENDPOINT",requests.get(BASE+f"/api/simulation-control/commands/{cid}/applied/{agent.run_id}",timeout=10).text,flush=True)
 agent._put=original_put
 for _ in range(30):
  agent.poll()
  if engine.flights[flight.flight_id].delay_minutes:break
  time.sleep(.1)
 print("RECOVERED",engine.flights[flight.flight_id].delay_minutes,flush=True)
 recovered=engine.flights[flight.flight_id]
 assert recovered.delay_minutes==10 and recovered.actual_departure==flight.actual_departure+timedelta(minutes=10)
 assert engine.states[flight.flight_id].history.iloc[0]["timestamp_utc"]==recovered.actual_departure
 events=requests.get(BASE+"/api/flight-events/flight/"+flight.flight_id,timeout=10).json()
 assert len(events)==1,events
 print("PASS: redelivery restored worker schedule from database, rebuilt seed and avoided duplicate event",flush=True)
finally:agent.close()
