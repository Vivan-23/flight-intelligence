import {useEffect,useMemo,useState} from 'react';
import {useFlightData} from './hooks/useFlightData';
import type {FlightView} from './types';
import FlightMap from './FlightMap';
import {FlightDetailPage} from './FlightDetailPage';
import {SimulationControlPanel} from './SimulationControlPanel';
import {FlightFilters} from './FlightFilters';
import {emptyFilters,flightStatus,matchesFilters} from './domain';
import {API_BASE_URL} from './api';
import {formatDate} from './formatters';
import './styles.css';
function LiveMap(){
 const {flights,states,airports,status,error,loading,retry,lastReceived}=useFlightData();
 const [prefix,setPrefix]=useState(''); const [selected,setSelected]=useState<string|null>(null);
 const [filters,setFilters]=useState({...emptyFilters}); const [controls,setControls]=useState(false);
 const [wall,setWall]=useState(()=>new Date());
 useEffect(()=>{const timer=setInterval(()=>setWall(new Date()),1000);return()=>clearInterval(timer)},[]);
 useEffect(()=>{let active=true;const refresh=async()=>{try{const r=await fetch(API_BASE_URL+'/api/simulation-control/status',{signal:AbortSignal.timeout(5000)});if(r.ok){const run=await r.json();if(active && run.flightPrefix)setPrefix(run.flightPrefix)}}catch{/* Retain current run until reconnect. */}};void refresh();const timer=setInterval(refresh,10000);return()=>{active=false;clearInterval(timer)}},[]);
 const scoped=useMemo(()=>prefix?flights.filter(f=>f.flightId.startsWith(prefix+'-')):flights,[flights,prefix]);
 const views=useMemo<FlightView[]>(()=>scoped.map(f=>({...f,state:states[f.flightId]})),[scoped,states]);
 const sim=Math.max(0,...views.map(v=>Date.parse(v.state?.timestampUtc||'')||0));
 const active=views.filter(f=>flightStatus(f,sim)==='Active');
 const visible=views.filter(f=>matchesFilters(f,filters,sim)&&Boolean(f.state));
 if(loading)return <main className="app-shell"><h1>Flight Intelligence</h1><p role="status">Connecting to live operations…</p></main>;
 return <main className="map-page">
 <FlightMap liveConnected={status==='connected'} scheduleFlights={views} flights={visible} airports={airports} selectedId={selected} onSelect={setSelected} simulationTime={sim} filtersContent={<details className="sidebar-filters"><summary>Filter flights</summary><FlightFilters value={filters} onChange={setFilters} flights={views} airports={airports}/></details>} fullPage />
 <nav className="map-toolbar" aria-label="Map navigation"><strong>Flight Intelligence</strong><button className="toolbar-button" aria-expanded={controls} aria-controls="simulation-popover" onClick={()=>setControls(v=>!v)}>Controls {controls?'−':'+'}</button><span className="toolbar-stat"><b>{active.length}</b> active</span><span className="toolbar-stat">● {status}</span><span className="toolbar-stat">Local {wall.toLocaleTimeString()}</span><span className="toolbar-stat">Simulation {sim?formatDate(sim)+' UTC':'waiting'}</span>
 {controls&&<div id="simulation-popover" className="control-popover"><SimulationControlPanel flights={scoped} airports={airports} onClose={()=>setControls(false)} onApplied={retry}/></div>}</nav>
 {(error||(lastReceived!==null&&wall.getTime()-lastReceived>30000))&&<p className="map-error" role="status">{error||'Waiting for live observations; positions may be stale.'}</p>}
 </main>;
}
export default function App(){const match=window.location.pathname.match(/^\/flights\/([^/]+)\/?$/);return match?<FlightDetailPage flightId={decodeURIComponent(match[1])}/>:<LiveMap/>}
