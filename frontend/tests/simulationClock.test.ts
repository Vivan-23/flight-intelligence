import {describe,it,expect} from 'vitest';
import {clockNow,monotonic,updateClock,DEFAULT_RATE,RESET_THRESHOLD_MS,type ClockState} from '../src/simulationClock';
const start:ClockState={anchor:null,rate:DEFAULT_RATE,online:false};
describe('simulation clock',()=>{
 it('advances from the backend sample at the simulation rate',()=>{
  const c=updateClock(start,{simulation:1_000_000,wall:5_000},true);
  expect(clockNow(c,5_000)).toBe(1_000_000);
  expect(clockNow(c,6_000)).toBe(1_000_000+DEFAULT_RATE*1000);
 });
 it('learns the real rate from consecutive heartbeats',()=>{
  let c=updateClock(start,{simulation:0,wall:0},true);
  for(let i=1;i<=20;i++)c=updateClock(c,{simulation:i*5000*4,wall:i*5000},true);
  expect(c.rate).toBeCloseTo(4,1);
 });
 it('ignores repeated identical heartbeats instead of slowing down',()=>{
  let c=updateClock(start,{simulation:0,wall:0},true);
  c=updateClock(c,{simulation:50_000,wall:5_000},true);
  const before=c.rate;
  c=updateClock(c,{simulation:50_000,wall:5_000},true);
  expect(c.rate).toBe(before);
 });
 it('freezes while the worker is offline',()=>{
  const c=updateClock(start,{simulation:42,wall:0},false);
  expect(clockNow(c,60_000)).toBe(42);
 });
 it('never shows small backward corrections but resets for a new run',()=>{
  expect(monotonic(10_000,9_000)).toBe(10_000);
  expect(monotonic(10_000,11_000)).toBe(11_000);
  const far=RESET_THRESHOLD_MS+10_000+1;
  expect(monotonic(far,9_000)).toBe(9_000);
 });
});
