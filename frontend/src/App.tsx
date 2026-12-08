import {useEffect,useMemo,useState} from 'react';
import {useFlightData} from './hooks/useFlightData';
import type {FlightView,Flight} from './types';
import FlightMap from './FlightMap';
import {FlightDetailPage} from './FlightDetailPage';
import {SimulationControlPanel} from './SimulationControlPanel';
import {HistoryPanel} from './HistoryPanel';
import {FlightFilters} from './FlightFilters';
import {emptyFilters,flightStatus,isDrawnOnMap,matchesFilters} from './domain';
import {formatDate,formatIst} from './formatters';
import {useSimulationClock} from './simulationClock';
import {airportTimetable} from './api';
import './styles.css';
function LiveMap(){
 const {flights,states,airports,status,error,loading,retry,lastReceived}=useFlightData();
 const {prefix,now:clockTime,online:clockOnline,airborne}=useSimulationClock(); const [selected,setSelected]=useState<string|null>(null);
 const [filters,setFilters]=useState({...emptyFilters}); const [controls,setControls]=useState(false);
 const [historyOpen,setHistoryOpen]=useState(false);
 const [historyStates,setHistoryStates]=useState<Record<string,FlightView['state']>|null>(null);
 const [loadedHistoryTime,setLoadedHistoryTime]=useState(0);
 const [historicalFlights,setHistoricalFlights]=useState<Flight[]>([]);
 const [wall,setWall]=useState(()=>new Date());
 useEffect(()=>{const timer=setInterval(()=>setWall(new Date()),1000);return()=>clearInterval(timer)},[]);
 const scoped=useMemo(()=>prefix?flights.filter(f=>f.flightId.startsWith(prefix+'-')):flights,[flights,prefix]);
 const views=useMemo<FlightView[]>(()=>(historyStates?historicalFlights:scoped).map(f=>({...f,state:(historyStates??states)[f.flightId]})),[scoped,states,historyStates,historicalFlights]);
 // Live time comes from the worker clock reported by the backend; the newest
 // observation is only a fallback before the first status response.
 const newestObservation=Math.max(0,...views.map(v=>Date.parse(v.state?.timestampUtc||'')||0));
 const sim=historyStates ? loadedHistoryTime : (clockTime||newestObservation);
 const scheduleDay=sim ? new Date(sim).toISOString().slice(0,10) : '';
 const airportCodes=useMemo(()=>Object.keys(airports).sort().join(','),[airports]);
 useEffect(()=>{
  if(loading || !prefix || !scheduleDay || historyStates)return;
  let cancelled=false; let timer: ReturnType<typeof setTimeout> | undefined;
  const codes=airportCodes ? airportCodes.split(',') : []; let index=0;
  const next=async()=>{
   if(cancelled || index>=codes.length)return;
   try { await airportTimetable(codes[index++],scheduleDay,prefix); } catch { /* Opening an airport retries it immediately. */ }
   if(!cancelled)timer=setTimeout(()=>void next(),400);
  };
  timer=setTimeout(()=>void next(),1000);
  return()=>{cancelled=true;clearTimeout(timer)};
 },[airportCodes,loading,prefix,scheduleDay,historyStates]);
 useEffect(()=>{setHistoryStates(null);setHistoryOpen(false);setSelected(null)},[prefix]);
 const active=views.filter(f=>["Active","Delayed"].includes(flightStatus(f,sim)));
 const visible=views.filter(f=>matchesFilters(f,filters,sim,airports)&&(historyStates?Boolean(f.state):isDrawnOnMap(f,sim)));
 if(loading)return <main className="app-shell"><h1>Flight Intelligence</h1><p role="status">Connecting to live operations…</p></main>;
 return <main className="map-page">
 <FlightMap liveConnected={status==='connected'} historyTime={historyStates ? sim : undefined} runPrefix={prefix} scheduleFlights={views} flights={visible} airports={airports} selectedId={selected} onSelect={setSelected} simulationTime={sim} filtersContent={<details className="sidebar-filters"><summary>Filter flights</summary><FlightFilters value={filters} onChange={setFilters} flights={views} airports={airports}/></details>} fullPage />
 <nav className="map-toolbar" aria-label="Map navigation"><strong>Flight Intelligence</strong><button className="toolbar-button" aria-expanded={controls} aria-controls="simulation-popover" onClick={()=>{setHistoryOpen(false);setControls(v=>!v)}}>Controls {controls?'−':'+'}</button><button className="toolbar-button" aria-expanded={historyOpen} onClick={()=>{setControls(false);setHistoryOpen(v=>!v)}}>History {historyOpen?'−':'+'}</button><span className="toolbar-stat" title={historyStates ? 'Recorded aircraft' : `${active.length} flights currently have recent map positions`}><b>{historyStates ? active.length : airborne ?? '—'}</b> {historyStates ? 'recorded' : 'airborne'}{!historyStates && airborne != null && active.length !== airborne ? ` · ${active.length} on map` : ''}</span><span className="toolbar-stat">● {historyStates?'History':status}</span><span className="toolbar-stat">Local {wall.toLocaleTimeString()}</span><span className="toolbar-stat" title={sim?formatDate(sim)+' UTC · '+(historyStates?'recorded time':clockOnline?'worker clock (live)':'worker clock paused'):undefined}>Simulation {sim?formatIst(sim)+' IST':'waiting'}{!historyStates&&clockTime>0&&!clockOnline?' (paused)':''}</span>
 {historyStates&&!historyOpen&&<button className="toolbar-button" onClick={()=>{setHistoryStates(null);setSelected(null)}}>Return to live</button>}
 {historyOpen&&<div className="control-popover"><HistoryPanel prefix={prefix} onSnapshot={(at,snapshot,roster)=>{setHistoricalFlights(roster);setLoadedHistoryTime(at);setHistoryStates(Object.fromEntries(snapshot.map(s=>[s.flightId,s])));setSelected(null)}} onClose={()=>setHistoryOpen(false)} onLive={()=>{setHistoryStates(null);setSelected(null);setHistoryOpen(false)}}/></div>}
 {controls&&<div id="simulation-popover" className="control-popover"><SimulationControlPanel flights={scoped} airports={airports} airborne={airborne} onClose={()=>setControls(false)} onApplied={retry}/></div>}</nav>
 {!historyStates&&(error||(lastReceived!==null&&wall.getTime()-lastReceived>30000))&&<span role="status" aria-label="Live observations delayed" title={error||'Live observations delayed'} style={{position:'fixed',top:8,right:8,width:9,height:9,borderRadius:'50%',background:'#ef4444',boxShadow:'0 0 0 3px #ef444433',zIndex:2000}}/>}
 </main>;
}
export default function App(){const match=window.location.pathname.match(/^\/flights\/([^/]+)\/?$/);return match?<FlightDetailPage flightId={decodeURIComponent(match[1])}/>:<LiveMap/>}

