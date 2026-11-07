import type { Airport, FlightView } from "./types";
import type { LatLngExpression } from "leaflet";
import { motion } from "./domain";
import { JourneyProgress } from "./JourneyProgress";
const number = (n: number | null | undefined, unit: string) =>
  n == null ? "—" : `${Math.round(n).toLocaleString()} ${unit}`;
function distance(a: number, b: number, c: number, d: number) {
  const rad = Math.PI / 180;
  const x =
    Math.sin(((c - a) * rad) / 2) ** 2 +
    Math.cos(a * rad) * Math.cos(c * rad) * Math.sin(((d - b) * rad) / 2) ** 2;
  return 6371 * 2 * Math.asin(Math.sqrt(Math.min(1, x)));
}
export function FlightInspector({
  flight,
  airports,
  points,
  firstPoint,
}: {
  flight: FlightView;
  airports: Record<string, Airport>;
  points: number;
  firstPoint?: LatLngExpression;
}) {
  const state = flight.state!;
  const origin = airports[flight.originAirportIcao],
    destination = airports[flight.destinationAirportIcao];
  const city = (airport?: Airport) =>
    airport?.city || airport?.name || "Unknown airport";
  const remaining = destination
    ? distance(
        state.latitude,
        state.longitude,
        destination.latitude,
        destination.longitude,
      )
    : null;
  const mismatch =
    origin &&
    Array.isArray(firstPoint) &&
    distance(firstPoint[0], firstPoint[1], origin.latitude, origin.longitude) >
      20;
  return (
    <section className="flight-inspector" aria-label="Selected flight details">
      <div className="inspector-header">
        <div>
          <small>{flight.airlineName}</small>
          <h2>{flight.flightNumber}</h2>
        </div>
        <span className="motion-badge">{motion(flight)}</span>
      </div>
      <div className="inspector-route">
        <div>
          <strong>{flight.originAirportIcao}</strong>
          <span>{city(origin)}</span>
          <small>{origin?.country === "IN" ? "India" : origin?.country}</small>
        </div>
        <span>→</span>
        <div>
          <strong>{flight.destinationAirportIcao}</strong>
          <span>{city(destination)}</span>
          <small>
            {destination?.country === "IN" ? "India" : destination?.country}
          </small>
        </div>
      </div>
      <JourneyProgress
        flightNumber={flight.flightNumber}
        departure={Date.parse(
          flight.actualDepartureUtc || flight.scheduledDepartureUtc,
        )}
        arrival={Date.parse(
          flight.actualArrivalUtc || flight.scheduledArrivalUtc,
        )}
        now={Date.parse(state.timestampUtc)}
      />
      <dl>
        <div>
          <dt>Altitude</dt>
          <dd>{number(state.altitudeFt, "ft")}</dd>
        </div>
        <div>
          <dt>Ground speed</dt>
          <dd>{number(state.groundSpeedKt, "kt")}</dd>
        </div>
        <div>
          <dt>Vertical speed</dt>
          <dd>{number(state.verticalRateFpm, "ft/min")}</dd>
        </div>
        <div>
          <dt>Heading</dt>
          <dd>{number(state.trackDeg, "°")}</dd>
        </div>
        <div>
          <dt>Direct distance remaining</dt>
          <dd>{number(remaining, "km")}</dd>
        </div>
        <div>
          <dt>Covered path</dt>
          <dd>{points.toLocaleString()} saved points</dd>
        </div>
      </dl>
      <div className="inspector-times">
        <span>
          Departure{" "}
          <b>
            {new Date(
              flight.actualDepartureUtc || flight.scheduledDepartureUtc,
            ).toLocaleTimeString("en-GB", {
              timeZone: "UTC",
              hour: "2-digit",
              minute: "2-digit",
            })}{" "}
            UTC
          </b>
        </span>
        <span>
          Scheduled arrival{" "}
          <b>
            {new Date(
              flight.actualArrivalUtc || flight.scheduledArrivalUtc,
            ).toLocaleTimeString("en-GB", {
              timeZone: "UTC",
              hour: "2-digit",
              minute: "2-digit",
            })}{" "}
            UTC
          </b>
        </span>
      </div>
      {mismatch && (
        <p className="quality-note">
          Earlier simulation started away from its assigned airport. This trail
          preserves the recorded positions.
        </p>
      )}
      <p className="guidance-note">
        Model guidance region: {state.phase.toLowerCase()} · based on distance
        to destination
      </p>
      <a
        className="detail-link"
        href={`/flights/${encodeURIComponent(flight.flightId)}`}
      >
        Full flight details & charts ↗
      </a>
      <footer>
        Last recorded position ·{" "}
        {new Date(state.timestampUtc).toLocaleTimeString("en-GB", {
          timeZone: "UTC",
        })}{" "}
        UTC · Simulated
      </footer>
    </section>
  );
}
