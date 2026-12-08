import { describe, it, expect } from "vitest";
import { mergeStates, flightStatus, matchesFilters, emptyFilters, motion, isDrawnOnMap } from "../src/domain";
import type { FlightState, FlightView } from "../src/types";
const state = (time:string,extra={}) => ({ flightId:"F1", timestampUtc:time, latitude:20, longitude:77, altitudeFt:20000, groundSpeedKt:300, verticalRateFpm:0, trackDeg:90, accelerationKtPerSec:0, turnRateDegPerSec:0, phase:"ENROUTE", ...extra } as FlightState);
const time="2026-11-23T06:30:00Z";
const flight = { flightId:"F1", flightNumber:"AI101", airlineName:"Air India", originAirportIcao:"VIDP", destinationAirportIcao:"VABB", scheduledDepartureUtc:"2026-11-23T06:00:00Z", actualDepartureUtc:"2026-11-23T06:00:00Z", scheduledArrivalUtc:"2026-11-23T08:00:00Z", actualArrivalUtc:"2026-11-23T08:00:00Z", status:"SCHEDULED", delayMinutes:0, isExtraFlight:false, isRerouted:false, state:state(time) } as FlightView;
describe("state ordering",()=>{
 it("does not rewind live state with an older REST snapshot",()=>{const live={F1:state(time)};expect(mergeStates(live,[state("2026-11-23T06:29:00Z")])).toBe(live);});
 it("keeps only newest event in an unordered batch",()=>{expect(mergeStates({},[state(time),state("2026-11-23T06:29:00Z"),state("2026-11-23T06:31:00Z")]).F1.timestampUtc).toBe("2026-11-23T06:31:00Z");});
 it("rejects invalid coordinates and timestamps",()=>{expect(mergeStates({},[state(time,{latitude:91}),state("bad"),state(time,{longitude:NaN})])).toEqual({});});
});
describe("truthful status and filters",()=>{
 it("does not claim arrived from schedule alone",()=>expect(flightStatus(flight,Date.parse("2026-11-23T09:00:00Z"))).toBe("Arrival time passed"));
 it("marks stale observations separately",()=>expect(flightStatus(flight,Date.parse("2026-11-23T06:32:00Z"))).toBe("No recent position"));
 it("honors cancellation even with a recent point",()=>expect(flightStatus({...flight,status:"CANCELLED"},Date.parse(time))).toBe("Cancelled"));
 it("never draws landed or stale aircraft on the map",()=>{
  const now=Date.parse(time);
  expect(isDrawnOnMap(flight,now)).toBe(true);
  expect(isDrawnOnMap({...flight,status:"ARRIVED"},now)).toBe(false);
  expect(isDrawnOnMap({...flight,status:"CANCELLED"},now)).toBe(false);
  expect(isDrawnOnMap(flight,now+5*60000)).toBe(false);
 });
 it("enforces the model phase filter",()=>{expect(matchesFilters(flight,{...emptyFilters,phase:"approach"},Date.parse(time))).toBe(false);});
 it("filters by ID and all route fields together",()=>{expect(matchesFilters(flight,{...emptyFilters,search:"f1",origin:"VIDP",destination:"VABB",airline:"Air India",phase:"ENROUTE"},Date.parse(time))).toBe(true);expect(matchesFilters(flight,{...emptyFilters,destination:"VOMM"},Date.parse(time))).toBe(false);});
 it("reports motion from measurements instead of unreliable phase",()=>expect(motion({...flight,state:state(time,{phase:"TERMINAL",verticalRateFpm:1000})})).toBe("Climbing"));
});
