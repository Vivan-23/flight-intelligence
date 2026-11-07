/** Screen animation between received positions; no estimated coordinates are persisted. */
export type Point = { lat: number; lng: number };
export function segmentDuration(samples: number[]): number {
  const valid = samples
    .filter((v) => Number.isFinite(v) && v > 0 && v < 120)
    .slice(-8);
  const seconds = valid.length
    ? valid.reduce((sum, v) => sum + v, 0) / valid.length
    : 1;
  return Math.max(1000, Math.min(30000, seconds * 1000));
}
export function interpolatePosition(
  from: Point,
  to: Point,
  progress: number,
): Point {
  const t = Math.max(0, Math.min(1, progress));
  const lonDelta = ((to.lng - from.lng + 540) % 360) - 180;
  const lng = ((from.lng + lonDelta * t + 540) % 360) - 180;
  return { lat: from.lat + (to.lat - from.lat) * t, lng };
}
