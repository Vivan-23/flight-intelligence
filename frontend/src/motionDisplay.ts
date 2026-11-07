/** Presentation-only movement. Never write these estimates to the backend. */
export const MAX_SIMULATED_SECONDS = 9;
export const MAX_WALL_SECONDS = 60;
const EARTH_RADIUS_KM = 6371.0088;
export type Point = { lat: number; lng: number };
export function expectedInterval(samples: number[]): number {
  const valid = samples
    .filter((v) => Number.isFinite(v) && v > 0 && v <= MAX_WALL_SECONDS)
    .slice(-8);
  if (!valid.length) return 10;
  return Math.max(
    2,
    Math.min(45, valid.reduce((a, b) => a + b, 0) / valid.length),
  );
}
export function estimatedSeconds(elapsed: number, expected: number): number {
  if (!Number.isFinite(elapsed) || elapsed <= 0) return 0;
  const bounded = Math.min(elapsed, MAX_WALL_SECONDS);
  return (
    MAX_SIMULATED_SECONDS * (1 - Math.exp(-bounded / Math.max(2, expected)))
  );
}
export function projectPosition(
  origin: Point,
  speedKnots: number | null | undefined,
  heading: number | null | undefined,
  elapsedSimSeconds: number,
): Point {
  if (
    speedKnots == null ||
    heading == null ||
    !Number.isFinite(speedKnots) ||
    !Number.isFinite(heading) ||
    speedKnots <= 0 ||
    elapsedSimSeconds <= 0
  )
    return origin;
  const angular =
    (((speedKnots * 1.852) / 3600) * elapsedSimSeconds) / EARTH_RADIUS_KM;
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
