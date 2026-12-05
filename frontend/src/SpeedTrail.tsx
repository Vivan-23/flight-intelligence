import { useMemo } from "react";
import { Polyline } from "react-leaflet";
import { canvas, type LatLngExpression } from "leaflet";
import { interpolatePosition } from "./motionDisplay";
export type TrailPoint = {
  timestamp: number;
  position: LatLngExpression;
  speed?: number | null;
};
export function speedColor(speed: number | null | undefined) {
  if (speed == null || !Number.isFinite(speed)) return "#94a3b8";
  const t = Math.max(0, Math.min(1, speed / 450));
  const a = t < 0.5 ? [250, 204, 21] : [163, 230, 53],
    b = t < 0.5 ? [163, 230, 53] : [34, 197, 94];
  const u = t < 0.5 ? t * 2 : (t - 0.5) * 2;
  return (
    "#" +
    a
      .map((v, i) =>
        Math.round(v + (b[i] - v) * u)
          .toString(16)
          .padStart(2, "0"),
      )
      .join("")
  );
}

type TrailPosition = [number, number];

/**
 * Leaflet treats a segment from +180° to -180° as a line across the whole
 * projected map. The flight has actually crossed the antimeridian, so split
 * that one segment at both edges of the map instead.
 */
export function splitAtAntimeridian(
  start: TrailPosition,
  end: TrailPosition,
): TrailPosition[][] {
  const [startLat, startLng] = start;
  const [endLat, endLng] = end;
  if (Math.abs(endLng - startLng) <= 180) return [[start, end]];

  const eastbound = startLng >= 0;
  const unwrappedEndLng = eastbound ? endLng + 360 : endLng - 360;
  const edge = eastbound ? 180 : -180;
  const oppositeEdge = -edge;
  const progress = (edge - startLng) / (unwrappedEndLng - startLng);
  const edgeLat = startLat + (endLat - startLat) * progress;

  const segments: TrailPosition[][] = [
    [start, [edgeLat, edge]],
    [[edgeLat, oppositeEdge], end],
  ];
  return segments.filter((segment) =>
    segment[0][0] !== segment[1][0] || segment[0][1] !== segment[1][1],
  );
}

export function trailBands(points: TrailPoint[]) {
  const bands = new Map<string, LatLngExpression[][]>();
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1],
      b = points[i];
    const x = a.position as [number, number],
      y = b.position as [number, number];
    for (let j = 0; j < 4; j++) {
      const start = interpolatePosition(
        { lat: x[0], lng: x[1] },
        { lat: y[0], lng: y[1] },
        j / 4,
      );
      const end = interpolatePosition(
        { lat: x[0], lng: x[1] },
        { lat: y[0], lng: y[1] },
        (j + 1) / 4,
      );
      const valid =
        a.speed != null &&
        b.speed != null &&
        Number.isFinite(a.speed) &&
        Number.isFinite(b.speed);
      const speed = valid
        ? a.speed! + ((b.speed! - a.speed!) * (j + 0.5)) / 4
        : null;
      const color = speedColor(
        speed == null ? null : Math.round(speed / 10) * 10,
      );
      const segments = bands.get(color) || [];
      segments.push(
        ...splitAtAntimeridian(
          [start.lat, start.lng],
          [end.lat, end.lng],
        ),
      );
      bands.set(color, segments);
    }
  }
  return [...bands];
}
export function SpeedTrail({ points }: { points: TrailPoint[] }) {
  const renderer = useMemo(() => canvas({ padding: 0.5 }), []);
  const bands = useMemo(() => trailBands(points), [points]);
  return (
    <>
      {bands.map(([color, positions]) => (
        <Polyline
          key={color}
          renderer={renderer}
          positions={positions}
          interactive={false}
          pathOptions={{ color, weight: 4, opacity: 0.95, lineCap: "round" }}
        />
      ))}
    </>
  );
}
