import { describe, it, expect } from "vitest";
import { speedColor, splitAtAntimeridian, trailBands } from "../src/SpeedTrail";
describe("recorded speed trail", () => {
  it("uses yellow through lime to green with fixed knot thresholds", () => {
    expect(speedColor(0)).toBe("#facc15");
    expect(speedColor(225)).toBe("#a3e635");
    expect(speedColor(450)).toBe("#22c55e");
    expect(speedColor(800)).toBe(speedColor(450));
    expect(speedColor(null)).toBe("#94a3b8");
  });
  it("retains speed changes and only draws between recorded endpoints", () => {
    const bands = trailBands([
      { timestamp: 0, position: [20, 77], speed: 0 },
      { timestamp: 1, position: [21, 78], speed: 450 },
    ]);
    expect(bands.length).toBe(4);
    const segments = bands.flatMap(([, s]) => s);
    expect(segments[0][0]).toEqual([20, 77]);
    expect(segments[3][1]).toEqual([21, 78]);
  });
  it("does not draw future points or color missing speeds as zero", () => {
    expect(
      trailBands([{ timestamp: 0, position: [20, 77], speed: 100 }]),
    ).toEqual([]);
    expect(
      trailBands([
        { timestamp: 0, position: [20, 77] },
        { timestamp: 1, position: [21, 78], speed: 100 },
      ])[0][0],
    ).toBe("#94a3b8");
  });
  it("splits a trail at the antimeridian instead of drawing across the map", () => {
    const segments = splitAtAntimeridian([20, 170], [24, -170]);
    expect(segments).toEqual([
      [[20, 170], [22, 180]],
      [[22, -180], [24, -170]],
    ]);
    expect(segments.every(([a, b]) => Math.abs(a[1] - b[1]) <= 180)).toBe(true);
  });
});
