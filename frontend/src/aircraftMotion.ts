import type { Point } from "./motionDisplay";
export type Observation = Point & {
  timestamp: number;
  speed: number | null;
  heading: number | null;
};
const deltaLon = (a: number, b: number) => ((b - a + 540) % 360) - 180;
const wrap = (n: number) => ((n + 540) % 360) - 180;
/** Persistent display-only velocity controller. Observations never reset position
 * or velocity. Estimates are not written back to the flight-state store. */
export class AircraftMotion {
  position: Point;
  private velocity = { lat: 0, lng: 0 };
  private desired = { lat: 0, lng: 0 };
  private target: Point;
  private previous: Observation | null = null;
  private receipt = 0;
  private clock: number;
  private scale = 1;
  constructor(point: Point, now: number) {
    this.position = { ...point };
    this.target = { ...point };
    this.clock = now;
  }
  observe(o: Observation, now: number) {
    if (
      !Number.isFinite(o.timestamp) ||
      (this.previous && o.timestamp <= this.previous.timestamp)
    )
      return;
    if (this.previous && now - this.receipt > 200) {
      const scale = Math.max(
        0.1,
        Math.min(
          10,
          (o.timestamp - this.previous.timestamp) / (now - this.receipt),
        ),
      );
      this.scale = this.scale * 0.7 + scale * 0.3;
    }
    const speed = ((Math.max(0, o.speed ?? 0) * 1.852) / 3600) * this.scale;
    const heading = ((o.heading ?? 0) * Math.PI) / 180;
    const valid =
      Number.isFinite(speed) && o.heading != null && Number.isFinite(heading);
    this.desired = valid
      ? {
          lat: (speed * Math.cos(heading)) / 111.195,
          lng:
            (speed * Math.sin(heading)) /
            (111.195 * Math.max(0.01, Math.cos((o.lat * Math.PI) / 180))),
        }
      : { lat: 0, lng: 0 };
    if (!this.previous) this.velocity = { ...this.desired };
    this.target = { lat: o.lat, lng: o.lng };
    this.previous = o;
    this.receipt = now;
  }
  step(now: number): Point {
    // Never replay a suspended tab's missing frames as one giant jump.
    let remaining = Math.min(0.1, Math.max(0, (now - this.clock) / 1000));
    this.clock = now;
    while (remaining > 0) {
      const dt = Math.min(1 / 120, remaining);
      remaining -= dt;
      this.target.lat += this.desired.lat * dt;
      this.target.lng = wrap(this.target.lng + this.desired.lng * dt);
      const cosine = Math.max(
        0.01,
        Math.cos((this.position.lat * Math.PI) / 180),
      );
      let correctionLat = (this.target.lat - this.position.lat) / 5;
      let correctionLng = deltaLon(this.position.lng, this.target.lng) / 5;
      const base = Math.hypot(this.desired.lat, this.desired.lng * cosine);
      const correction = Math.hypot(correctionLat, correctionLng * cosine);
      // A late observation may be behind the displayed estimate. Slow down
      // instead of reversing or snapping back to the old coordinate.
      const limit =
        correction > 0 ? Math.min(1, (base * 0.75) / correction) : 1;
      correctionLat *= limit;
      correctionLng *= limit;
      const blend = 1 - Math.exp(-dt / 1.2);
      this.velocity.lat +=
        (this.desired.lat + correctionLat - this.velocity.lat) * blend;
      this.velocity.lng +=
        (this.desired.lng + correctionLng - this.velocity.lng) * blend;
      this.position = {
        lat: this.position.lat + this.velocity.lat * dt,
        lng: wrap(this.position.lng + this.velocity.lng * dt),
      };
    }
    return this.position;
  }
  get heading() {
    return (
      ((Math.atan2(
        this.velocity.lng * Math.cos((this.position.lat * Math.PI) / 180),
        this.velocity.lat,
      ) *
        180) /
        Math.PI +
        360) %
      360
    );
  }
}
