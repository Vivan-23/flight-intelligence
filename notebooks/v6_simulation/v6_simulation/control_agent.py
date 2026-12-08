"""Run-scoped, acknowledged simulation controls. All effects occur at tick boundaries."""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from dataclasses import replace
from datetime import timedelta
from typing import Any

import pika
import requests

from .config import AIRPORTS, INTERNATIONAL_AIRPORT_ROWS, INTERNATIONAL_EXPANSION_ROWS
from .engine import RecursiveFlightState, _utc
from .scheduler import _duration_minutes
from .schemas import FlightInstance
from .route_capacity import reserve_departure
from .config import _haversine
from .traffic_control import LIVE_ROUTE_SEPARATION_MINUTES, TrafficRegulator, validate_range

AIRLINES = {"AI", "6E", "UK", "IX", "SG"}
WEATHER = {"THUNDERSTORM", "HEAVY_RAIN", "FOG", "HIGH_WIND"}

class RecoveryBlocked(RuntimeError):
    pass

class RejectedCommand(ValueError):
    pass

class ControlAgent:
    def __init__(self, url, backend_url, engine, predictor, publisher, state_type, seed_builder, weekly_events=None, flight_prefix="", run_id=None, checkpoint_callback=None):
        self.url=url; self.backend=backend_url.rstrip("/"); self.engine=engine
        self.predictor=predictor; self.publisher=publisher; self.state_type=state_type; self.seed_builder=seed_builder; self.flight_prefix=flight_prefix
        self.run_id=uuid.UUID(str(run_id)) if run_id else uuid.uuid4(); self.checkpoint_callback=checkpoint_callback; self.queue=f"simulation.commands.{self.run_id.hex}"
        self.connection=None; self.channel=None; self.results={}; self.session=requests.Session()
        self.traffic=TrafficRegulator(self)
        self._connect()
        # Register international airports so they are selectable in the UI.
        for code, *_ in INTERNATIONAL_AIRPORT_ROWS + INTERNATIONAL_EXPANSION_ROWS: self.publisher._ensure_airport(code)
        self.heartbeat()
        self.weekly_events=weekly_events or []
        self.save_weekly_events()
        # ML inference for a tick can take minutes. A separate HTTP heartbeat
        # prevents the control plane from mistaking slow inference for a crash.
        self._stop_heartbeat=threading.Event()
        self._heartbeat_thread=threading.Thread(target=self._heartbeat_loop,daemon=True)
        self._heartbeat_thread.start()

    def _heartbeat_loop(self):
        # Frequent heartbeats keep the browser's simulation clock accurate.
        while not self._stop_heartbeat.wait(5):
            try: self.heartbeat()
            except requests.RequestException as exc: print(f"Control heartbeat failed: {exc}",flush=True)

    def save_weekly_events(self):
        response=self.session.post(self.backend+"/api/simulation-control/worker/weekly-events",json={"runId":str(self.run_id),"events":self.weekly_events},timeout=10)
        response.raise_for_status()

    def _connect(self):
        self.connection=pika.BlockingConnection(pika.URLParameters(self.url))
        self.channel=self.connection.channel()
        self.channel.queue_declare(queue=self.queue,durable=True,arguments={"x-expires":86400000})

    def _post(self, path, body):
        response=self.session.post(self.backend+path,json=body,timeout=10)
        response.raise_for_status()

    def _set_traffic_range(self, data):
        try:
            self.traffic.range=validate_range(data)
        except ValueError as exc:
            raise RejectedCommand(str(exc)) from exc
        if self.traffic.range is None:
            return "Airborne traffic regulation turned off."
        low,high=self.traffic.range
        return f"Airborne traffic target set to {low}–{high} aircraft (currently {self.traffic.airborne})."

    def _put(self, path, body):
        response=self.session.put(self.backend+path,json=body,timeout=10)
        response.raise_for_status()

    def heartbeat(self):
        response=requests.post(self.backend+"/api/simulation-control/worker",json={"runId":str(self.run_id),"queueName":self.queue,"simulationTime":self.engine.now.isoformat(),"flightPrefix":self.flight_prefix,
            "trafficMin":self.traffic.range[0] if self.traffic.range else None,"trafficMax":self.traffic.range[1] if self.traffic.range else None,
            "airborne":self.traffic.airborne},timeout=5)
        response.raise_for_status()

    def _seed(self, flight):
        # Stable across retries, without changing an existing flight's seed.
        number=int.from_bytes(hashlib.sha256(flight.flight_id.encode()).digest()[:4],"big")
        seed=self.seed_builder(flight,seed=number)
        target=AIRPORTS[flight.destination]
        return (RecursiveFlightState(flight=flight,history=seed,step_seconds=self.engine.simulation_step_seconds),
                self.state_type(flight.flight_id,seed,target.lat,target.lon))

    def _new_flight(self, command_id, data):
        origin=str(data.get("origin","")).upper().strip(); destination=str(data.get("destination","")).upper().strip()
        airline=str(data.get("airline","")).upper().strip(); number=str(data.get("flightNumber","")).upper().strip()
        minutes=data.get("departureInMinutes")
        if origin not in AIRPORTS or destination not in AIRPORTS or origin==destination: raise RejectedCommand("Choose two different supported airports.")
        if AIRPORTS[origin].country != "IN" and AIRPORTS[destination].country != "IN": raise RejectedCommand("International flights must start or end in India.")
        if airline not in AIRLINES or not number or len(number)>20 or not number.isalnum(): raise RejectedCommand("Use a supported airline and an alphanumeric flight number (up to 20 characters).")
        if isinstance(minutes,bool) or not isinstance(minutes,int) or not 1<=minutes<=720: raise RejectedCommand("Departure must be 1–720 simulation minutes from now.")
        fid=(self.flight_prefix+"-" if self.flight_prefix else "")+"CTRL-"+uuid.UUID(command_id).hex[:20].upper()
        if fid in self.engine.flights: return f"Flight {fid} already added."
        distance=_haversine(AIRPORTS[origin],AIRPORTS[destination])
        departure=_utc(self.engine.now)+timedelta(minutes=minutes)
        arrival=departure+timedelta(minutes=_duration_minutes(distance))
        flight=FlightInstance(flight_id=fid,base_flight_id=fid,week=1,day_of_week=departure.isoweekday(),origin=origin,destination=destination,scheduled_departure=departure,scheduled_arrival=arrival,actual_departure=departure,actual_arrival=arrival,status="SCHEDULED",airline=airline,flight_number=number,aircraft_id="",aircraft_model="GENERIC",distance_km=round(distance,1),route_id="CONTROL",extra_flight=True)
        flight=reserve_departure(flight,self.engine.flights.values(), separation_minutes=LIVE_ROUTE_SEPARATION_MINUTES)
        state, v5=self._seed(flight)
        # Prepare seed and V5 state before writing the flight to the backend.
        self.publisher.provision([flight])
        self.engine.flights[fid]=flight; self.engine.states[fid]=state; self.predictor.states[fid]=v5
        return f"Added {number} ({origin} → {destination}); departure {flight.actual_departure.isoformat()} simulation time (route wait: {flight.delay_minutes} min)."

    def _changes(self, command_id, kind, data):
        now=_utc(self.engine.now)
        if kind=="airport_weather":
            airport=str(data.get("airport","")).upper().strip(); weather=str(data.get("weather","")).upper().strip()
            minutes=data.get("delayMinutes"); window=data.get("windowMinutes")
            if airport not in AIRPORTS or weather not in WEATHER: raise RejectedCommand("Choose a supported airport and weather event.")
            if isinstance(window,bool) or not isinstance(window,int) or not 10<=window<=360: raise RejectedCommand("Weather window must be 10–360 simulation minutes.")
            affected=[f for f in self.engine.flights.values() if f.origin==airport and f.status!="CANCELLED" and now < _utc(f.actual_departure) <= now+timedelta(minutes=window)]
            description=f"{weather.replace('_',' ').title()} at {airport}: delayed {len(affected)} upcoming departures by {minutes} minutes."
        else:
            fid=str(data.get("flightId","")).strip(); flight=self.engine.flights.get(fid)
            if flight is None: raise RejectedCommand("Flight is not part of this running simulation.")
            if flight.status=="CANCELLED" or _utc(flight.actual_departure)<=now: raise RejectedCommand("Only flights that have not departed can be changed.")
            affected=[flight];minutes=data.get("delayMinutes")
            description=(f"Cancelled {flight.flight_number} before departure." if kind=="cancel_flight" else f"Delayed {flight.flight_number} by {minutes} minutes.")
        if len(affected)>500: raise RejectedCommand("Too many flights affected; use a smaller time window.")
        if kind!="cancel_flight" and (isinstance(minutes,bool) or not isinstance(minutes,int) or not 1<=minutes<=240): raise RejectedCommand("Delay must be 1–240 minutes.")
        prepared=[]; changes=[]
        affected_ids={f.flight_id for f in affected}
        booked=[f for f in self.engine.flights.values() if f.flight_id not in affected_ids]
        route_wait=0
        for old in sorted(affected,key=lambda f:(f.actual_departure,f.flight_id)):
            if kind=="cancel_flight":
                updated=replace(old,status="CANCELLED"); state=None; v5=None
            else:
                if old.delay_minutes+minutes>1440: raise RejectedCommand("A flight would exceed the maximum 24-hour delay.")
                updated=replace(old,actual_departure=old.actual_departure+timedelta(minutes=minutes),actual_arrival=old.actual_arrival+timedelta(minutes=minutes),delay_minutes=old.delay_minutes+minutes)
                reserved=reserve_departure(updated,booked)
                route_wait+=reserved.delay_minutes-updated.delay_minutes
                updated=reserved
                if updated.delay_minutes>1440: raise RejectedCommand("No route slot within the 24-hour delay limit; choose a later flight or smaller delay.")
                booked.append(updated)
                state,v5=self._seed(updated)
            prepared.append((updated,state,v5))
            changes.append({"flightId":updated.flight_id,"status":updated.status,"departure":updated.actual_departure.isoformat(),"arrival":updated.actual_arrival.isoformat(),"delayMinutes":updated.delay_minutes})
        if route_wait: description+=f" Additional route/aircraft waiting: {route_wait} minutes across affected flights."
        self._put(f"/api/simulation-control/commands/{command_id}/apply-changes",{"runId":str(self.run_id),"simulationTime":now.isoformat(),"description":description,"changes":changes})
        for flight,state,v5 in prepared:
            self.engine.flights[flight.flight_id]=flight
            if state is not None: self.engine.states[flight.flight_id]=state; self.predictor.states[flight.flight_id]=v5
        return description

    def _recover_applied_changes(self, command_id):
        response=self.session.get(self.backend+f"/api/simulation-control/commands/{command_id}/applied/{self.run_id}",timeout=10)
        if response.status_code==409: return False
        response.raise_for_status()
        prepared=[]
        for item in response.json()["changes"]:
            old=self.engine.flights.get(item["flightId"])
            if old is None: raise RecoveryBlocked("Applied command references a flight absent from the simulation")
            updated=replace(old,status=item["status"],actual_departure=_utc(item["departure"]),actual_arrival=_utc(item["arrival"]),delay_minutes=item["delayMinutes"])
            if updated==old: continue
            if _utc(old.actual_departure)<=_utc(self.engine.now) or _utc(updated.actual_departure)<=_utc(self.engine.now):
                raise RecoveryBlocked("Cannot safely reseed a flight that may already have departed")
            state,v5=(None,None) if updated.status=="CANCELLED" else self._seed(updated)
            prepared.append((updated,state,v5))
        for flight,state,v5 in prepared:
            self.engine.flights[flight.flight_id]=flight
            if state is not None:self.engine.states[flight.flight_id]=state;self.predictor.states[flight.flight_id]=v5
        return True

    def poll(self):
        if self.connection is None or self.connection.is_closed: self._connect()
        for _ in range(5):
            method,properties,body=self.channel.basic_get(self.queue,auto_ack=False)
            if method is None: break
            try:
                command=json.loads(body); cid=str(uuid.UUID(command["id"])); run_id=uuid.UUID(command["runId"])
                if run_id != self.run_id: raise RejectedCommand("Command belongs to a different simulation run.")
                if cid in self.results:
                    status,message,completed_in_db=self.results[cid]
                else:
                    claim=self.session.put(self.backend+f"/api/simulation-control/commands/{cid}/claim/{self.run_id}",timeout=10)
                    if claim.status_code == 409 and command.get("kind")=="set_traffic_range":
                        self._set_traffic_range(command.get("payload") or {})
                        if self.checkpoint_callback:self.checkpoint_callback()
                        self.channel.basic_ack(method.delivery_tag)
                        continue
                    if claim.status_code == 409:
                        kind=command["kind"]; data=command.get("payload")
                        recovered=self._recover_applied_changes(cid)
                        if recovered and kind=="add_flight":
                            # The unique command-derived ID makes provisioning idempotent.
                            fid=(self.flight_prefix+"-" if self.flight_prefix else "")+"CTRL-"+uuid.UUID(cid).hex[:20].upper()
                            if fid not in self.engine.flights:
                                db=self.session.get(self.backend+f"/api/flights/{fid}",timeout=10)
                                if db.status_code!=200: raise RecoveryBlocked("Applied added flight is missing from database")
                                self._new_flight(cid,data)
                                saved=db.json(); flight=self.engine.flights[fid]
                                if _utc(saved["actualDepartureUtc"])!=_utc(flight.actual_departure) or _utc(saved["actualArrivalUtc"])!=_utc(flight.actual_arrival):
                                    raise RecoveryBlocked("Recovered added flight does not match database")
                            recovered=True
                        if recovered:
                            if self.checkpoint_callback:self.checkpoint_callback()
                            self.channel.basic_ack(method.delivery_tag)
                        else:self.channel.basic_reject(method.delivery_tag,requeue=False)
                        continue
                    claim.raise_for_status()
                    kind=command["kind"]; data=command.get("payload")
                    if not isinstance(data,dict): raise RejectedCommand("Command payload must be an object.")
                    if kind=="add_flight": message=self._new_flight(cid,data); completed_in_db=False
                    elif kind in {"delay_flight","cancel_flight","airport_weather"}: message=self._changes(cid,kind,data); completed_in_db=True
                    elif kind=="set_traffic_range": message=self._set_traffic_range(data); completed_in_db=False
                    else: raise RejectedCommand("Unsupported command.")
                    status="APPLIED";self.results[cid]=(status,message,completed_in_db)
                if not completed_in_db:
                    self._put(f"/api/simulation-control/commands/{cid}/result",{"runId":str(self.run_id),"status":status,"message":message})
                if self.checkpoint_callback:self.checkpoint_callback()
                self.channel.basic_ack(method.delivery_tag)
            except RecoveryBlocked:
                self.channel.basic_nack(method.delivery_tag,requeue=True)
                raise
            except RejectedCommand as exc:
                try:
                    self._put(f"/api/simulation-control/commands/{cid}/result",{"runId":str(self.run_id),"status":"REJECTED","message":str(exc)})
                    self.channel.basic_ack(method.delivery_tag)
                except requests.RequestException:
                    self.channel.basic_nack(method.delivery_tag,requeue=True);break
            except (ValueError,KeyError,TypeError) as exc:
                print(f"Rejected malformed simulation command: {type(exc).__name__}",flush=True)
                self.channel.basic_reject(method.delivery_tag,requeue=False)
            except Exception as exc:
                print(f"Simulation command deferred: {type(exc).__name__}: {exc}",flush=True)
                self.channel.basic_nack(method.delivery_tag,requeue=True)
                raise RecoveryBlocked("Control command could not be committed safely") from exc

    def close(self):
        self._stop_heartbeat.set()
        self._heartbeat_thread.join(timeout=6)
        try: self.session.delete(self.backend+f"/api/simulation-control/worker/{self.run_id}",timeout=3)
        except requests.RequestException: pass
        if self.connection is not None and self.connection.is_open: self.connection.close()
        self.session.close()
