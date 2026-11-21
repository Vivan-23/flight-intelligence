import type { Airport, FlightView } from "./types";
import { motion } from "./domain";
import {
  formatNumber,
  formatDate,
  formatDuration,
  formatRemainingTime,
  airportLocation,
} from "./formatters";
export function FlightCard({
  flight,
  airports,
  selected,
  onSelect,
}: {
  flight: FlightView;
  airports: Record<string, Airport>;
  selected: boolean;
  onSelect: () => void;
}) {
  const state = flight.state!;
  const departure = Date.parse(
    flight.actualDepartureUtc || flight.scheduledDepartureUtc,
  );
  const arrival = Date.parse(
    flight.actualArrivalUtc || flight.scheduledArrivalUtc,
  );
  const now = Date.parse(state.timestampUtc);
  const valid =
    Number.isFinite(departure) &&
    Number.isFinite(arrival) &&
    Number.isFinite(now) &&
    arrival > departure;
  const progress = valid
    ? Math.max(
        0,
        Math.min(100, ((now - departure) / (arrival - departure)) * 100),
      )
    : 0;
  return (
    <article
      className={`flight-card${selected ? " flight-card--selected" : ""}`}
    >
      <div className="flight-card__heading">
        <div>
          <strong>{flight.flightNumber}</strong>
          <p>
            {flight.airlineName} · {flight.flightId}
          </p>
        </div>
        <span className="phase">{motion(flight)}</span>
      </div>
      <div className="route">
        <div>
          <strong>{flight.originAirportIcao}</strong>
          <span className="airport-location">
            {airportLocation(airports[flight.originAirportIcao])}
          </span>
          <small>DEPARTURE</small>
        </div>
        <span>→</span>
        <div>
          <strong>{flight.destinationAirportIcao}</strong>
          <span className="airport-location">
            {airportLocation(airports[flight.destinationAirportIcao])}
          </span>
          <small>DESTINATION</small>
        </div>
      </div>
      <div
        className="journey"
        role="progressbar"
        aria-label={`Estimated time progress for ${flight.flightNumber}`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(progress)}
      >
        <div className="journey__fill" style={{ width: `${progress}%` }} />
        <span
          className="journey__plane"
          style={{ left: `${progress}%` }}
          aria-hidden="true"
        >
          ✈
        </span>
      </div>
      <div className="journey-labels">
        <span>
          {valid
            ? `${Math.round(progress)}% of scheduled time`
            : "Schedule unavailable"}
        </span>
        <span>
          {valid
            ? now >= arrival
              ? `Delayed ${formatRemainingTime((now - arrival) / 60000)}`
              : `${formatRemainingTime((arrival - now) / 60000)} remaining`
            : "—"}
        </span>
      </div>
      <dl>
        <div>
          <dt>Departure · UTC</dt>
          <dd>{formatDate(departure)}</dd>
        </div>
        <div>
          <dt>Scheduled arrival · UTC</dt>
          <dd>{formatDate(arrival)}</dd>
        </div>
        <div>
          <dt>Scheduled duration</dt>
          <dd>{valid ? formatDuration((arrival - departure) / 60000) : "—"}</dd>
        </div>
        <div>
          <dt>Altitude</dt>
          <dd>{formatNumber(state.altitudeFt, "ft")}</dd>
        </div>
        <div>
          <dt>Ground speed</dt>
          <dd>{formatNumber(state.groundSpeedKt, "kt")}</dd>
        </div>
        <div>
          <dt>Last update · UTC</dt>
          <dd>{formatDate(now)}</dd>
        </div>
      </dl>
      <button className="map-select" onClick={onSelect} aria-pressed={selected}>
        {selected ? "Trail shown on map" : "Show covered path"}
      </button>
    </article>
  );
}
