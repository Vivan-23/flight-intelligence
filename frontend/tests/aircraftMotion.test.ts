import { describe, it, expect } from "vitest";
import { AircraftMotion } from "../src/aircraftMotion";
const observation = {
  lat: 20,
  lng: 77,
  timestamp: 10000,
  speed: 250,
  heading: 90,
};
function run(m: AircraftMotion, start: number, frames: number) {
  const deltas: number[] = [];
  for (let i = 1; i <= frames; i++) {
    const before = m.position.lng;
    m.step(start + (i * 1000) / 60);
    deltas.push(m.position.lng - before);
  }
  return deltas;
}
describe("persistent aircraft motion", () => {
  it("moves on every frame through a 90 second observation gap", () => {
    const m = new AircraftMotion(observation, 0);
    m.observe(observation, 0);
    const d = run(m, 0, 5400);
    expect(Math.min(...d)).toBeGreaterThan(0);
    expect(Math.max(...d) / Math.min(...d)).toBeLessThan(1.01);
  });
  it("does not snap or reverse when a late point arrives behind the estimate", () => {
    const m = new AircraftMotion(observation, 0);
    m.observe(observation, 0);
    run(m, 0, 600);
    const p = { ...m.position };
    m.observe({ ...observation, lng: 77.0001, timestamp: 20000 }, 10000);
    expect(m.position).toEqual(p);
    const d = run(m, 10000, 600);
    expect(Math.min(...d)).toBeGreaterThan(0);
    expect(Math.max(...d)).toBeLessThan(0.0001);
  });
  it("ignores duplicate and older observations", () => {
    const m = new AircraftMotion(observation, 0);
    m.observe(observation, 0);
    m.observe({ ...observation, heading: 270 }, 100);
    m.observe({ ...observation, timestamp: 1, heading: 270 }, 200);
    expect(run(m, 200, 60).every((x) => x > 0)).toBe(true);
  });
  it("does not leap after a suspended tab resumes", () => {
    const m = new AircraftMotion(observation, 0);
    m.observe(observation, 0);
    m.step(300000);
    expect(m.position.lng - 77).toBeLessThan(0.001);
  });
  it("does not invent motion without speed", () => {
    const m = new AircraftMotion(observation, 0);
    m.observe({ ...observation, speed: null }, 0);
    run(m, 0, 600);
    expect(m.position).toEqual({ lat: 20, lng: 77 });
  });
  it("changes direction gradually without resetting position", () => {
    const m = new AircraftMotion(observation, 0);
    m.observe(observation, 0);
    run(m, 0, 60);
    const before = { ...m.position };
    m.observe(
      { ...observation, ...before, heading: 0, timestamp: 20000 },
      1000,
    );
    m.step(1016);
    expect(m.heading).toBeGreaterThan(80);
    expect(m.position.lng).toBeGreaterThan(before.lng);
    expect(m.position.lat).toBeGreaterThan(before.lat);
  });
});
