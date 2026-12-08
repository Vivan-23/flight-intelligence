import {useEffect,useRef,useState} from 'react';
import {API_BASE_URL} from './api';

/** Snapshot of the worker's clock as reported by the backend. */
export type ClockSample={simulation:number;wall:number};

export type ClockState={
  anchor:ClockSample|null;
  /** Simulated milliseconds per wall millisecond (worker target is 10×). */
  rate:number;
  online:boolean;
};

export const DEFAULT_RATE=10;
const MAX_RATE=60;
const RATE_SMOOTHING=0.3;
/** Worker heartbeats arrive every 5 s; four missed ones mean it has stopped. */
export const STALE_HEARTBEAT_MS=20000;
/** A backwards jump larger than this is a new run or a recovery, not jitter. */
export const RESET_THRESHOLD_MS=5*60000;

/** Fold a new backend sample into the clock, smoothing the measured rate. */
export function updateClock(state:ClockState,sample:ClockSample,online:boolean):ClockState{
  const previous=state.anchor;
  let rate=state.rate;
  if(previous&&online){
    const wallDelta=sample.wall-previous.wall;
    const simDelta=sample.simulation-previous.simulation;
    if(wallDelta>500&&simDelta>=0){
      rate+=(Math.min(MAX_RATE,simDelta/wallDelta)-rate)*RATE_SMOOTHING;
    }
  }
  return {anchor:sample,rate,online};
}

/** Simulation time (epoch ms) at a given wall time; frozen while offline. */
export function clockNow(state:ClockState,wall:number){
  if(!state.anchor)return 0;
  const elapsed=Math.max(0,wall-state.anchor.wall);
  return state.anchor.simulation+(state.online?state.rate*elapsed:0);
}

/**
 * Never show time running backwards because of small estimate corrections;
 * jump immediately for a new run or recovery (large backwards step).
 */
export function monotonic(previous:number,next:number){
  if(!previous||next>=previous||previous-next>RESET_THRESHOLD_MS)return next;
  return previous;
}

/**
 * Live simulation clock driven by the backend's worker clock
 * (/api/simulation-control/status), advanced smoothly between polls.
 * Also returns the active run's flight-ID prefix from the same endpoint.
 */
export function useSimulationClock(pollMs=5000,tickMs=250){
  const [prefix,setPrefix]=useState('');
  const [now,setNow]=useState(0);
  const [online,setOnline]=useState(false);
  const [airborne,setAirborne]=useState<number|null>(null);
  const clock=useRef<ClockState>({anchor:null,rate:DEFAULT_RATE,online:false});
  useEffect(()=>{
    let active=true;
    const refresh=async()=>{
      try{
        const r=await fetch(API_BASE_URL+'/api/simulation-control/status',{signal:AbortSignal.timeout(5000)});
        if(!r.ok||!active)return;
        const run=await r.json();
        setAirborne(typeof run.airborne==='number' ? run.airborne : null);
        if(run.flightPrefix)setPrefix(run.flightPrefix);
        // simulationTime was true at heartbeatAt (the worker's report), not
        // now; anchoring to heartbeatAt keeps the clock right between reports.
        const simulation=Date.parse(run.simulationTime??'');
        const reported=Date.parse(run.heartbeatAt??'');
        if(Number.isFinite(simulation)){
          const wall=Number.isFinite(reported)?Math.min(reported,Date.now()):Date.now();
          // Freeze once heartbeats stop instead of running into the future.
          const live=Boolean(run.online)&&Date.now()-wall<STALE_HEARTBEAT_MS;
          clock.current=updateClock(clock.current,{simulation,wall},live);
          setOnline(live);
        }
      }catch{/* Keep the last clock until the backend answers again. */}
    };
    void refresh();
    const poll=setInterval(refresh,pollMs);
    const tick=setInterval(()=>setNow(previous=>monotonic(previous,clockNow(clock.current,Date.now()))),tickMs);
    return()=>{active=false;clearInterval(poll);clearInterval(tick)};
  },[pollMs,tickMs]);
  return {prefix,now,online,airborne};
}
