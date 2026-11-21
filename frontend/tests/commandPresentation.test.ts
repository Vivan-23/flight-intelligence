import {describe,it,expect,vi} from 'vitest';
vi.mock('../src/api',()=>({API_BASE_URL:'',api:{listAirports:vi.fn()}}));
import {parseAddedFlight} from '../src/SimulationControlPanel';
describe('flight request results',()=>{
 it('extracts the actual departure and route wait',()=>{expect(parseAddedFlight('Added I816 (RJTT → VABB); departure 2026-12-08T05:19:00+00:00 simulation time (route wait: 1419 min).')).toEqual({number:'I816',origin:'RJTT',destination:'VABB',departure:'2026-12-08T05:19:00+00:00',wait:1419})});
 it('supports older messages without a route wait',()=>{expect(parseAddedFlight('Added AI9901 (VIDP → EGLL); departure 2026-12-07T05:41:10+00:00 simulation time.')?.wait).toBe(null)});
 it('does not misinterpret other messages',()=>{expect(parseAddedFlight('Waiting for the simulation worker.')).toBe(null)});
});
