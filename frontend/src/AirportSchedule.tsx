import { useEffect, useState } from "react";
import type { Airport, FlightView } from "./types";
import { API_BASE_URL, airportTimetable, cachedAirportTimetable, type AirportTimetable } from "./api";
import {airportWeather} from './airportWeather';
type Weather = {
  events: { name?: string; day?: number; severity?: number }[];
  controls: { payload: { weather?: string }; message?: string }[];
};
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
  simulationTime,
  runPrefix = "",
  historyMode = false,
}: {
  airport: Airport;
  airports: Record<string, Airport>;
  flights: FlightView[];
  onClose: () => void;
  simulationTime?: number;
  runPrefix?: string;
  historyMode?: boolean;
}) {
  const [weather, setWeather] = useState<Weather | null>(null);
  const [weatherError, setWeatherError] = useState(false);
  useEffect(() => {
    let cancelled = false;
    let busy = false;
    const load = async () => {
      if (busy) return;
      busy = true;
      try {
        const response = await fetch(
          API_BASE_URL +
            "/api/simulation-control/airport-weather/" +
            encodeURIComponent(airport.icaoCode),
          { signal: AbortSignal.timeout(10000) },
        );
        if (!response.ok) throw new Error("Weather unavailable");
        const data = (await response.json()) as Weather;
        if (!cancelled) {
          setWeather(data);
          setWeatherError(false);
        }
      } catch {
        if (!cancelled) setWeatherError(true);
      } finally {
        busy = false;
      }
    };
    void load();
    const timer = setInterval(() => void load(), 15000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [airport.icaoCode]);
  const [direction, setDirection] = useState<"departures" | "arrivals">(
    "departures",
  );
  const latest = Math.max(
    0,
    ...flights.map((f) => Date.parse(f.state?.timestampUtc || "") || 0),
  );
  const conditions=airportWeather(airport,simulationTime || latest);
  const [day, setDay] = useState(
    simulationTime || latest ? new Date(simulationTime || latest).toISOString().slice(0, 10) : "",
  );
  const [timetable, setTimetable] = useState<AirportTimetable | null>(null);
  const [scheduleError, setScheduleError] = useState(false);
  const [scheduleLoading, setScheduleLoading] = useState(false);
  useEffect(() => {
    if (!day && (simulationTime || latest)) setDay(new Date(simulationTime || latest).toISOString().slice(0, 10));
  }, [day, simulationTime, latest]);
  useEffect(() => {
    if (historyMode || !day || !runPrefix) return;
    let cancelled = false, busy = false;
    const cached = cachedAirportTimetable(airport.icaoCode, day, runPrefix);
    setTimetable(cached ?? null);
    setScheduleLoading(!cached);
    setScheduleError(false);
    const load = async () => {
      if (busy) return;
      busy = true;
      try {
        const data = await airportTimetable(airport.icaoCode, day, runPrefix, true);
        if (!cancelled) { setTimetable(data); setScheduleError(false); }
      } catch { if (!cancelled) setScheduleError(true); }
      finally { busy = false; if (!cancelled) setScheduleLoading(false); }
    };
    void load();
    const timer = setInterval(() => void load(), 15000);
    return () => { cancelled = true; clearInterval(timer); };
  }, [airport.icaoCode, day, runPrefix, historyMode]);
  const departure = direction === "departures";
  const relevant = (historyMode ? flights : (departure ? timetable?.departures : timetable?.arrivals) ?? []).filter(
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
      <p className="eyebrow">AIRPORT DETAILS</p>
      <h2>{airport.city || airport.name}</h2>
      <p className="note">
        {airport.icaoCode} ·{" "}
        {airport.country === "IN" ? "India" : airport.country} · All times UTC
      </p>
      <p>{airport.name}</p>
      <dl className="airport-facts">
        <div>
          <dt>ICAO</dt>
          <dd>{airport.icaoCode}</dd>
        </div>
        <div>
          <dt>Time zone</dt>
          <dd>{airport.timeZone || "Not available"}</dd>
        </div>
        <div>
          <dt>Latitude</dt>
          <dd>{airport.latitude.toFixed(4)}°</dd>
        </div>
        <div>
          <dt>Longitude</dt>
          <dd>{airport.longitude.toFixed(4)}°</dd>
        </div>
      </dl>
      <section
        className="airport-weather"
        aria-label="Simulated airport weather"
      >
        <h3>Simulated weather</h3>
        <p className="note">Generated for simulation time · not live measurements.</p>
        {conditions ? <>
          <div style={{display:'flex',alignItems:'center',gap:14,margin:'12px 0'}}>
            <span aria-hidden="true" style={{fontSize:36}}>{conditions.icon}</span>
            <div><strong style={{fontSize:28}}>{conditions.temperature}°C</strong><div>{conditions.condition}</div></div>
          </div>
          <dl className="airport-facts">
            <div><dt>Wind</dt><dd>{conditions.wind} kt · {conditions.direction}°</dd></div>
            <div><dt>Gusts</dt><dd>{conditions.gust} kt</dd></div>
            <div><dt>Visibility</dt><dd>{conditions.visibility} km</dd></div>
            <div><dt>Humidity</dt><dd>{conditions.humidity}%</dd></div>
            <div><dt>Cloud cover</dt><dd>{conditions.cloud}%</dd></div>
            <div><dt>Pressure</dt><dd>{conditions.pressure} hPa</dd></div>
          </dl>
          <p className="note">As of {new Date(conditions.timestamp).toLocaleString('en-GB',{timeZone:airport.timeZone||'UTC'})} · {airport.timeZone||'UTC'}</p>
        </> : <p role="status">Waiting for the simulation clock to generate conditions.</p>}
        {weatherError ? (
          <p role="status">Weather events unavailable. Retrying…</p>
        ) : !weather ? (
          <p>Loading weather events…</p>
        ) : (
          <>
            {!weather.events.length && !weather.controls.length && (
              <p className="note">No scenario weather events recorded.</p>
            )}
            {!!weather.events.length && (
              <>
                <strong>Weekly scenario</strong>
                <ul>
                  {weather.events.map((e, i) => (
                    <li key={i}>
                      {e.name?.replaceAll("_", " ") || "Weather event"}
                      {e.day != null ? " · day " + (e.day + 1) : ""}
                      {e.severity != null
                        ? " · severity " + Math.round(e.severity * 100) + "%"
                        : ""}
                    </li>
                  ))}
                </ul>
              </>
            )}
            {!!weather.controls.length && (
              <>
                <strong>Applied weather controls</strong>
                <ul>
                  {weather.controls.map((e, i) => (
                    <li key={i}>
                      {e.message || e.payload.weather?.replaceAll("_", " ")}
                    </li>
                  ))}
                </ul>
              </>
            )}
            <p className="note">Scenario actions above affect flight scheduling. Generated conditions are illustrative and do not change flight predictions.</p>
          </>
        )}
      </section>
      <h3>Flight schedule</h3>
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
        {`${(historyMode || timetable) ? `${rows.length} flights · ` : ""}Times are scheduled / adjusted, not confirmed movements.`}
      </p>
      {!historyMode && (scheduleLoading || !day || !runPrefix) && <p role="status">Loading airport schedule…</p>}
      {!historyMode && scheduleError && <p role="status">Schedule unavailable. Retrying…</p>}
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
        {!rows.length && (historyMode || (!scheduleLoading && !scheduleError && Boolean(timetable))) && (
          <p className="empty">No {direction} scheduled for this date.</p>
        )}
      </div>
    </section>
  );
}
