"""Run against an isolated test API and RabbitMQ; never against live data."""
from datetime import timedelta
from types import SimpleNamespace
import time
import uuid
import json
import pika
import requests
from v5_seed_builder import make_v5_seed
from v6_simulation.scheduler import build_base_week
from v6_simulation.scheduled_engine import ScheduledRealtimeEngine
from v6_simulation.backend_publisher import BackendPublisher
from v6_simulation.rabbitmq_publisher import RabbitMQPublisher
from v6_simulation.control_agent import ControlAgent

BASE="http://api:8080"; RABBIT="amqp://flighttest:flighttest@rabbitmq:5672/%2F"
class FakeV5:
    def __init__(self, fid, seed, lat, lon): self.fid=fid
flight=build_base_week("2030-01-07")[0]
flight.flight_id="TEST-"+uuid.uuid4().hex[:12]; flight.base_flight_id=flight.flight_id
seed=make_v5_seed(flight,seed=42)
predictor=SimpleNamespace(states={flight.flight_id:FakeV5(flight.flight_id,seed,0,0)})
engine=ScheduledRealtimeEngine([flight],{flight.flight_id:seed},predictor,start_time=flight.actual_departure-timedelta(minutes=20))
publisher=BackendPublisher(BASE);publisher.wait_until_ready();publisher.provision([flight])
agent=ControlAgent(RABBIT,BASE,engine,predictor,publisher,FakeV5,make_v5_seed,[{"type":"WEATHER","airport":flight.origin,"day":1}])

def command(kind,payload,expected="APPLIED"):
    response=requests.post(BASE+"/api/simulation-control/commands",json={"kind":kind,"payload":payload},timeout=10)
    if not response.ok: raise AssertionError((response.status_code,response.text))
    cid=response.json()["id"];agent.poll()
    records=requests.get(BASE+"/api/simulation-control/commands",timeout=10).json()
    record=next(c for c in records if c["id"]==cid)
    assert record["status"]==expected,record
    return record
try:
    assert requests.get(BASE+"/api/simulation-control/status",timeout=10).json()["online"]
    assert requests.get(BASE+"/api/simulation-control/weekly-events",timeout=10).json()["items"][0]["type"]=="WEATHER"
    agent.weekly_events=[{"type":"WEATHER","day":i+1} for i in range(120)];agent.save_weekly_events()
    page=requests.get(BASE+"/api/simulation-control/weekly-events?page=3&pageSize=50",timeout=10).json()
    assert page["totalPages"]==3 and len(page["items"])==20,page
    blocked=requests.post(BASE+"/api/simulation-control/worker",json={"runId":str(uuid.uuid4()),"queueName":"invalid","simulationTime":engine.now.isoformat()},timeout=10)
    assert blocked.status_code==400
    command("add_flight",{"origin":"VIDP","destination":"EGLL","airline":"AI","flightNumber":"AI9999","departureInMinutes":10})
    added=next(f for f in engine.flights.values() if f.flight_number=="AI9999")
    assert added.destination=="EGLL" and added.flight_id in predictor.states
    for _ in range(60): snapshot=engine.step()
    assert any(f["flight_id"]==added.flight_id for f in snapshot["flights"])
    queue=RabbitMQPublisher(RABBIT);queue.publish_snapshot(snapshot);queue.close()
    for _ in range(30):
        history=requests.get(BASE+f"/api/flight-trajectory-points/flight/{added.flight_id}/covered-path",timeout=10).json()
        if history:break
        time.sleep(.2)
    assert history and history[0]["latitude"] is not None
    original=engine.flights[flight.flight_id].actual_departure
    delay_data={"flightId":flight.flight_id,"delayMinutes":10}
    delay_record=command("delay_flight",delay_data)
    duplicate=json.dumps({"id":delay_record["id"],"runId":str(agent.run_id),"kind":"delay_flight","payload":delay_data}).encode()
    connection=pika.BlockingConnection(pika.URLParameters(RABBIT));channel=connection.channel();channel.basic_publish("",agent.queue,duplicate);connection.close()
    agent.poll()
    assert engine.flights[flight.flight_id].actual_departure==original+timedelta(minutes=10)
    stored=requests.get(BASE+f"/api/flights/{flight.flight_id}",timeout=10).json()
    assert stored["delayMinutes"]==10
    command("airport_weather",{"airport":flight.origin,"weather":"FOG","delayMinutes":15,"windowMinutes":120})
    assert engine.flights[flight.flight_id].delay_minutes==25
    events=requests.get(BASE+f"/api/flight-events/flight/{flight.flight_id}",timeout=10).json()
    assert len(events)==2,events # Duplicate delivery must not add a second delay event.
    command("cancel_flight",{"flightId":added.flight_id},"REJECTED")
    command("cancel_flight",{"flightId":flight.flight_id})
    assert engine.flights[flight.flight_id].status=="CANCELLED"
    assert requests.get(BASE+f"/api/flights/{flight.flight_id}",timeout=10).json()["status"]=="CANCELLED"
    pending=requests.post(BASE+"/api/simulation-control/commands",json={"kind":"delay_flight","payload":{"flightId":flight.flight_id,"delayMinutes":10}},timeout=10).json()["id"]
    agent.close()
    assert not requests.get(BASE+"/api/simulation-control/status",timeout=10).json()["online"]
    replacement=ControlAgent(RABBIT,BASE,engine,predictor,publisher,FakeV5,make_v5_seed,[])
    try:
        records=requests.get(BASE+"/api/simulation-control/commands",timeout=10).json()
        assert next(c for c in records if c["id"]==pending)["status"]=="ABANDONED"
    finally: replacement.close()
    print("PASS: paged weekly events, long-distance seed, state persistence, delay, duplicate delivery, weather, cancellation, airborne rejection and run replacement")
finally:
    if agent.connection is not None and agent.connection.is_open: agent.close()
