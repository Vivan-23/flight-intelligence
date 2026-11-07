import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { SimulationControlPanel } from "../src/SimulationControlPanel";
const fixtures=vi.hoisted(()=>({listAirports:vi.fn()}));
vi.mock("../src/api",()=>({API_BASE_URL:"http://api",api:{listAirports:fixtures.listAirports}}));
afterEach(()=>{cleanup();vi.unstubAllGlobals();vi.restoreAllMocks();});
it("submits a flight command only to an online worker and shows queued status",async()=>{
 const airports=[{icaoCode:"VIDP",name:"Delhi",latitude:28,longitude:77},{icaoCode:"EGLL",name:"London",latitude:51,longitude:0}];fixtures.listAirports.mockResolvedValue(airports);
 let sent:any=null;
 vi.stubGlobal("fetch",vi.fn(async (url:string, options?:RequestInit)=>{
  const path=String(url);
  if(options?.method==="POST"){sent=JSON.parse(String(options.body));return new Response(JSON.stringify({id:"123",status:"QUEUED"}),{status:202});}
  if(path.endsWith("/status"))return new Response(JSON.stringify({online:true,runId:"run",simulationTime:"2026-12-07T05:00:00Z"}));
  if(path.includes("/weekly-events"))return new Response(JSON.stringify({items:[],totalPages:0}));
  return new Response(JSON.stringify(sent?[{id:"123",runId:"run",kind:"add_flight",status:"QUEUED",createdAt:"2026-11-07T00:00:00Z"}]:[]));
 }));
 render(<SimulationControlPanel flights={[]} airports={Object.fromEntries(airports.map(a=>[a.icaoCode,a]))} onClose={()=>{}} onApplied={()=>{}}/>);
 await waitFor(()=>expect(screen.getByText(/Control worker online/)).toBeTruthy());
 fireEvent.change(screen.getByLabelText("Destination"),{target:{value:"EGLL"}});
 fireEvent.click(screen.getAllByRole("button",{name:"Add flight"})[1]);
 await waitFor(()=>expect(sent?.kind).toBe("add_flight"));
 expect(sent.payload.destination).toBe("EGLL");expect(await screen.findByText("QUEUED")).toBeTruthy();
});
it("keeps submit disabled while the worker is offline",async()=>{
 fixtures.listAirports.mockResolvedValue([]);
 vi.stubGlobal("fetch",vi.fn(async (url:string)=>new Response(JSON.stringify(String(url).endsWith("/status")?{online:false}:String(url).includes("/weekly-events")?{items:[],totalPages:0}:[]))));
 render(<SimulationControlPanel flights={[]} airports={{}} onClose={()=>{}} onApplied={()=>{}}/>);
 await waitFor(()=>expect(screen.getByText(/Control worker offline/)).toBeTruthy());
 expect((screen.getAllByRole("button",{name:"Add flight"})[1] as HTMLButtonElement).disabled).toBe(true);
});
