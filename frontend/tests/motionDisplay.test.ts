import { describe, expect, it } from "vitest";
import { interpolatePosition, segmentDuration } from "../src/motionDisplay";
describe("observed-point animation", () => {
  it("moves gradually from the displayed point to the received point", () => {
    const from = {lat:20,lng:77}, to = {lat:21,lng:78};
    expect(interpolatePosition(from,to,0)).toEqual(from);
    expect(interpolatePosition(from,to,.5)).toEqual({lat:20.5,lng:77.5});
    expect(interpolatePosition(from,to,1)).toEqual(to);
  });
  it("starts a new segment exactly where an interrupted animation stopped", () => {
    const current = interpolatePosition({lat:0,lng:0},{lat:2,lng:2},.4);
    expect(interpolatePosition(current,{lat:3,lng:3},0)).toEqual(current);
  });
  it("uses the shortest route across the date line", () => {
    expect(Math.abs(interpolatePosition({lat:0,lng:179},{lat:0,lng:-179},.5).lng)).toBe(180);
  });
  it("adapts duration to measured update intervals and bounds it", () => {
    expect(segmentDuration([5, 10, 15])).toBe(10000);
    expect(segmentDuration([.1])).toBe(1000);
    expect(segmentDuration([80])).toBe(30000);
    expect(segmentDuration([])).toBe(1000);
  });
});

import { displayPosition, extrapolatedPosition, GAP_MOTION_MS } from "../src/motionDisplay";
describe("30 second gap motion",()=>{
  it("continues moving through a gap and stops estimating after 30 seconds",()=>{const p={lat:20,lng:77};const early=extrapolatedPosition(p,200,90,10000),late=extrapolatedPosition(p,200,90,30000);expect(early.lng).toBeGreaterThan(p.lng);expect(late.lng).toBeGreaterThan(early.lng);expect(extrapolatedPosition(p,200,90,60000)).toEqual(late);expect(GAP_MOTION_MS).toBe(30000);});
  it("starts a new update at the exact current displayed position",()=>{const from={lat:20,lng:77},to={lat:21,lng:78};expect(displayPosition(from,to,0,5000,200,90)).toEqual(from);});
  it("does not guess movement when heading or speed is missing",()=>{const p={lat:20,lng:77};expect(extrapolatedPosition(p,null,90,10000)).toEqual(p);expect(extrapolatedPosition(p,200,null,10000)).toEqual(p);});
});
