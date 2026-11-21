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

// Display-only dead reckoning: cap the estimate to eight simulated seconds
// over a maximum of 30 real seconds. It is never saved to the database.
export const GAP_MOTION_MS = 30000;
export const MAX_ESTIMATED_SIM_SECONDS = 8;
const EARTH_KM = 6371.0088;
export function extrapolatedPosition(
  origin: Point,
  speedKnots: number | null | undefined,
  heading: number | null | undefined,
  elapsedMs: number,
): Point {
  if (
    speedKnots == null ||
    heading == null ||
    !Number.isFinite(speedKnots) ||
    !Number.isFinite(heading) ||
    speedKnots <= 0 ||
    elapsedMs <= 0
  )
    return origin;
  const simSeconds =
    MAX_ESTIMATED_SIM_SECONDS * Math.min(1, elapsedMs / GAP_MOTION_MS);
  const angular = (((speedKnots * 1.852) / 3600) * simSeconds) / EARTH_KM;
  const bearing = (heading * Math.PI) / 180,
    lat = (origin.lat * Math.PI) / 180,
    lon = (origin.lng * Math.PI) / 180;
  const lat2 = Math.asin(
    Math.sin(lat) * Math.cos(angular) +
      Math.cos(lat) * Math.sin(angular) * Math.cos(bearing),
  );
  const lon2 =
    lon +
    Math.atan2(
      Math.sin(bearing) * Math.sin(angular) * Math.cos(lat),
      Math.cos(angular) - Math.sin(lat) * Math.sin(lat2),
    );
  return {
    lat: (lat2 * 180) / Math.PI,
    lng: (((lon2 * 180) / Math.PI + 540) % 360) - 180,
  };
}
export function displayPosition(
  from: Point, observed: Point, elapsedMs: number, transitionMs: number,
  speed: number | null | undefined, heading: number | null | undefined,
  previousObserved?: Point | null,
): Point {
  const elapsed = Math.max(0, elapsedMs);
  // Catch up to the previous observation, then gradually chase the newest.
  const catchupMs = previousObserved ? Math.min(2000, Math.max(250, transitionMs * 0.25)) : 0;
  if (previousObserved && elapsed < catchupMs)
    return interpolatePosition(from, previousObserved, elapsed / catchupMs);
  const start = previousObserved ?? from;
  const chasing = elapsed - catchupMs;
  const progress = 1 - Math.exp(-chasing / Math.max(1000, transitionMs));
  const target = extrapolatedPosition(observed, speed, heading, chasing);
  return interpolatePosition(start, target, progress);
}
