import { describe, expect, it } from "vitest";
import { estimatedSeconds, expectedInterval, MAX_SIMULATED_SECONDS, MAX_WALL_SECONDS, projectPosition } from "../src/motionDisplay";
describe("display-only motion",()=>{
 it("moves in the reported direction at a bounded distance",()=>{const start={lat:20,lng:77};const p=projectPosition(start,200,90,9);expect(p.lng).toBeGreaterThan(start.lng);expect(Math.abs(p.lat-start.lat)).toBeLessThan(.001);});
 it("slows prediction and caps it after a missing update",()=>{expect(estimatedSeconds(10,10)).toBeGreaterThan(estimatedSeconds(5,10));expect(estimatedSeconds(1000,10)).toBeLessThan(MAX_SIMULATED_SECONDS);expect(estimatedSeconds(1000,10)).toBe(estimatedSeconds(MAX_WALL_SECONDS,10));});
 it("handles missing speed or heading without inventing movement",()=>{const p={lat:20,lng:77};expect(projectPosition(p,null,90,5)).toEqual(p);expect(projectPosition(p,100,null,5)).toEqual(p);});
 it("uses recent measured cadence and excludes bad samples",()=>{expect(expectedInterval([1,10,30])).toBeCloseTo(41/3);expect(expectedInterval([0,Infinity,1000])).toBe(10);});
});
