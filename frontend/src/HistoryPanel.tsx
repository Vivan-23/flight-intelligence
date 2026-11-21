import {useEffect, useMemo, useRef, useState} from 'react';
import {API_BASE_URL} from './api';
import type {FlightState,Flight} from './types';

type RecordedRun={prefix:string;first:string;last:string};
const minute=60_000;
const dateLabel=(value:number,includeTime=true)=>new Intl.DateTimeFormat(undefined,{dateStyle:'medium',...(includeTime?{timeStyle:'short'}:{})}).format(value);
const periodLabel=(run:RecordedRun,currentPrefix:string)=>{
 const start=Date.parse(run.first),end=Date.parse(run.last);
 const name=run.prefix===currentPrefix?'Current simulation':'Saved simulation';
 return `${name} · ${dateLabel(start,false)} – ${dateLabel(end,false)}`;
};

export function HistoryPanel({prefix,onSnapshot,onLive,onClose}:{prefix:string;onSnapshot:(at:number,states:FlightState[],flights:Flight[])=>void;onLive:()=>void;onClose:()=>void}){
 const [runs,setRuns]=useState<RecordedRun[]>([]);
 const [selectedPrefix,setSelectedPrefix]=useState(prefix);
 const [range,setRange]=useState<{first:string|null;last:string|null}|null>(null);
 const [chosen,setChosen]=useState(0);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState('');
 const [count,setCount]=useState<number|null>(null);
 const request=useRef<AbortController|null>(null);
 const selectedRun=useMemo(()=>runs.find(run=>run.prefix===selectedPrefix),[runs,selectedPrefix]);
 const first=range?.first?Date.parse(range.first):0;
 const last=range?.last?Date.parse(range.last):0;

 useEffect(()=>{
  const controller=new AbortController();
  void fetch(`${API_BASE_URL}/api/flight-trajectory-points/history/runs`,{signal:controller.signal})
   .then(async r=>{if(!r.ok)throw new Error();return r.json() as Promise<RecordedRun[]>})
   .then(data=>{if(controller.signal.aborted)return;setRuns(data);if(!data.some(run=>run.prefix===prefix)&&data.length)setSelectedPrefix(data[0].prefix)})
   .catch(()=>{if(!controller.signal.aborted)setError('History could not be loaded. Try closing and opening History again.');});
  return()=>controller.abort();
 },[prefix]);
 useEffect(()=>{
  const controller=new AbortController();
  setRange(null);setCount(null);setBusy(false);setError('');
  if(!selectedPrefix)return;
  void fetch(`${API_BASE_URL}/api/flight-trajectory-points/history/range?runPrefix=${encodeURIComponent(selectedPrefix)}`,{signal:controller.signal})
   .then(async r=>{if(!r.ok)throw new Error();return r.json()})
   .then(data=>{if(controller.signal.aborted)return;setRange(data);if(data.last)setChosen(Date.parse(data.last))})
   .catch(()=>{if(!controller.signal.aborted)setError('This saved simulation could not be opened.');});
  return()=>{controller.abort();request.current?.abort()};
 },[selectedPrefix]);
 function moveBy(minutes:number){setChosen(current=>Math.max(first,Math.min(last,current+minutes*minute)))}
 async function viewMoment(){
  if(!first||!last||chosen<first||chosen>last){setError('Choose a time on the slider first.');return;}
  request.current?.abort();const controller=new AbortController();request.current=controller;
  setBusy(true);setError('');
  try{
   const response=await fetch(`${API_BASE_URL}/api/flight-trajectory-points/history/snapshot?at=${encodeURIComponent(new Date(chosen).toISOString())}&runPrefix=${encodeURIComponent(selectedPrefix)}`,{signal:controller.signal});
   if(!response.ok)throw new Error();
   const data=await response.json();if(controller.signal.aborted)return;
   const roster:Flight[]=[];
   for(let i=0;i<data.flights.length;i+=8){
    if(controller.signal.aborted)return;
    roster.push(...await Promise.all(data.flights.slice(i,i+8).map(async(state:FlightState)=>{
     const flight=await fetch(`${API_BASE_URL}/api/flights/${encodeURIComponent(state.flightId)}`,{signal:controller.signal});
     if(!flight.ok)throw new Error();return flight.json() as Promise<Flight>;
    })));
   }
   if(controller.signal.aborted)return;
   onSnapshot(chosen,data.flights,roster);setCount(data.flights.length);
  }catch{if(!controller.signal.aborted)setError('That moment could not be loaded. Please try again.');}
  finally{if(!controller.signal.aborted)setBusy(false)}
 }
 return <section className="control-page" aria-label="Flight history">
  <div style={{display:'flex',justifyContent:'space-between',alignItems:'center'}}><h1>Look back in time</h1><button onClick={onClose} aria-label="Close history">×</button></div>
  <p>Choose a saved period, pick a time, then show the aircraft that were there.</p>
  <label style={{display:'grid',gap:8}}>1. Saved period
   <select value={selectedPrefix} onChange={event=>setSelectedPrefix(event.target.value)} style={{width:'100%',minWidth:0}} aria-label="Saved period">
    {!runs.length&&<option value={prefix}>Loading saved periods…</option>}
    {runs.map(run=><option key={run.prefix} value={run.prefix}>{periodLabel(run,prefix)}</option>)}
   </select>
  </label>
  {first&&last?<>
   <div style={{display:'grid',gap:8,marginTop:16}}>
    <strong>2. Choose a time</strong>
    <output aria-live="polite">{dateLabel(chosen)}</output>
    <input aria-label="Choose historical time" type="range" min={first} max={last} step={minute} value={Math.max(first,Math.min(last,chosen))} onChange={event=>setChosen(Number(event.target.value))}/>
    <div style={{display:'flex',justifyContent:'space-between',gap:8,fontSize:12}}><span>{dateLabel(first,false)}</span><span>{dateLabel(last,false)}</span></div>
    <div style={{display:'flex',gap:8,flexWrap:'wrap'}}><button className="toolbar-button" disabled={busy||chosen<=first} onClick={()=>moveBy(-10)}>← 10 min</button><button className="toolbar-button" disabled={busy||chosen>=last} onClick={()=>moveBy(10)}>10 min →</button><button className="toolbar-button" disabled={busy} onClick={()=>setChosen(first)}>Beginning</button><button className="toolbar-button" disabled={busy} onClick={()=>setChosen(last)}>Latest</button></div>
   </div>
   <button className="toolbar-button" style={{width:'100%',marginTop:16}} disabled={busy} onClick={()=>void viewMoment()}>{busy?'Loading aircraft…':'Show aircraft at this time'}</button>
  </>:<p role="status">Loading available times…</p>}
  {count!==null&&<p role="status">{count?`${count} aircraft were recorded at this time.`:'No aircraft were recorded at this time.'}</p>}
  {selectedRun&&<p style={{fontSize:12}}>This saved period runs from {dateLabel(Date.parse(selectedRun.first))} to {dateLabel(Date.parse(selectedRun.last))}.</p>}
  {error&&<p role="alert">{error}</p>}
  <button className="toolbar-button" disabled={busy} onClick={()=>{request.current?.abort();onLive()}}>Back to live map</button>
 </section>;
}
