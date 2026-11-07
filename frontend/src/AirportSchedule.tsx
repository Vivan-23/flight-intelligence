import { useState } from "react";
import type { Airport, FlightView } from "./types";
const utcDay = (value: string) =>
  Number.isFinite(Date.parse(value))
    ? new Date(value).toISOString().slice(0, 10)
    : "";
const time = (value: string) =>
  Number.isFinite(Date.parse(value))
    ? new Date(value).toLocaleTimeString("en-GB", {
        timeZone: "UTC",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
export function AirportSchedule({
  airport,
  airports,
  flights,
  onClose,
}: {
  airport: Airport;
  airports: Record<string, Airport>;
  flights: FlightView[];
  onClose: () => void;
}) {
  const [direction, setDirection] = useState<"departures" | "arrivals">(
    "departures",
  );
  const latest = Math.max(
    0,
    ...flights.map((f) => Date.parse(f.state?.timestampUtc || "") || 0),
  );
  const [day, setDay] = useState(
    latest ? new Date(latest).toISOString().slice(0, 10) : "",
  );
  const departure = direction === "departures";
  const relevant = flights.filter(
    (f) =>
      (departure ? f.originAirportIcao : f.destinationAirportIcao) ===
      airport.icaoCode,
  );
  const scheduled = (f: FlightView) =>
    departure ? f.scheduledDepartureUtc : f.scheduledArrivalUtc;
  const adjusted = (f: FlightView) =>
    departure
      ? f.actualDepartureUtc || f.scheduledDepartureUtc
      : f.actualArrivalUtc || f.scheduledArrivalUtc;
  const rows = relevant
    .filter((f) => !day || utcDay(scheduled(f)) === day)
    .sort((a, b) => Date.parse(scheduled(a)) - Date.parse(scheduled(b)));
  return (
    <section
      className="airport-schedule flight-inspector"
      aria-label={`${airport.name} schedule`}
    >
      <button
        className="panel-close"
        aria-label="Close airport schedule"
        onClick={onClose}
      >
        ×
      </button>
      <p className="eyebrow">AIRPORT SCHEDULE</p>
      <h2>{airport.city || airport.name}</h2>
      <p className="note">
        {airport.icaoCode} ·{" "}
        {airport.country === "IN" ? "India" : airport.country} · All times UTC
      </p>
      <div className="schedule-tabs">
        <button
          aria-pressed={departure}
          onClick={() => setDirection("departures")}
        >
          Departures
        </button>
        <button
          aria-pressed={!departure}
          onClick={() => setDirection("arrivals")}
        >
          Arrivals
        </button>
      </div>
      <label className="schedule-date">
        Schedule date{" "}
        <input
          type="date"
          value={day}
          onChange={(e) => setDay(e.target.value)}
        />
      </label>
      <p className="note">
        {rows.length} flights · Times are scheduled / adjusted, not confirmed
        movements.
      </p>
      <div className="schedule-list">
        {rows.map((f) => {
          const code = departure
            ? f.destinationAirportIcao
            : f.originAirportIcao;
          const other = airports[code];
          const delay = Math.round(
            (Date.parse(adjusted(f)) - Date.parse(scheduled(f))) / 60000,
          );
          return (
            <article className="schedule-flight" key={f.flightId}>
              <div>
                <strong>{f.flightNumber}</strong>
                <small>{f.airlineName}</small>
                <span>
                  {other?.city || other?.name || code} · {code}
                </span>
              </div>
              <div>
                <strong>{time(scheduled(f))}</strong>
                <small>
                  {f.status === "CANCELLED"
                    ? "Cancelled"
                    : delay > 0
                      ? `${time(adjusted(f))} · +${delay} min`
                      : "On schedule"}
                </small>
                {f.isExtraFlight && <small>Extra flight</small>}
              </div>
            </article>
          );
        })}
        {!rows.length && (
          <p className="empty">No {direction} scheduled for this date.</p>
        )}
      </div>
    </section>
  );
}
