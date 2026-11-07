import { useEffect, useMemo, useState } from "react";
import { api, type CoveredPoint } from "./api";
import { useFlightData } from "./hooks/useFlightData";
import { HistoryChart } from "./HistoryChart";
import { FlightCard } from "./FlightCard";
import FlightMap from "./FlightMap";
import { formatDate, formatNumber } from "./formatters";
export function FlightDetailPage({ flightId }: { flightId: string }) {
  const { flights, states, airports, status, error, loading, retry } =
    useFlightData(flightId);
  const [history, setHistory] = useState<CoveredPoint[]>([]);
  const [historyError, setHistoryError] = useState(false);
  const [selected, setSelected] = useState<string | null>(flightId);
  const state = states[flightId];
  const flight = flights[0];
  const view = useMemo(
    () => (flight ? { ...flight, state } : null),
    [flight, state],
  );
  useEffect(() => {
    let active = true,
      busy = false;
    const load = async () => {
      if (busy) return;
      busy = true;
      try {
        const points = await api.coveredPath(flightId);
        if (active) {
          setHistory(points);
          setHistoryError(false);
        }
      } catch {
        if (active) setHistoryError(true);
      } finally {
        busy = false;
      }
    };
    void load();
    const timer = setInterval(() => void load(), 15000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [flightId]);
  const points = useMemo(() => {
    const map = new Map(history.map((p) => [Date.parse(p.timestampUtc), p]));
    if (state) map.set(Date.parse(state.timestampUtc), state);
    return [...map.values()].sort(
      (a, b) => Date.parse(a.timestampUtc) - Date.parse(b.timestampUtc),
    );
  }, [history, state]);
  return (
    <main className="app-shell detail-page">
      <a className="open-map" href="/">
        ← Live operations
      </a>
      <header className="topbar">
        <div>
          <p className="eyebrow">FLIGHT DETAIL</p>
          <h1>{flight?.flightNumber || flightId}</h1>
          <p className="subtitle">
            {flight?.airlineName} · {flightId}
          </p>
        </div>
        <span className={`connection connection--${status}`}>
          <span />
          {status}
        </span>
      </header>
      {error && (
        <div role="alert" className="error-banner">
          {error}
          <button onClick={retry}>Retry connection</button>
        </div>
      )}
      {loading && (
        <p role="status" className="empty">
          Loading flight…
        </p>
      )}
      {view && (
        <>
          <section className="detail-summary">
            <div>
              <small>Aircraft</small>
              <strong>{flight.aircraftRegistration || "Not assigned"}</strong>
            </div>
            <div>
              <small>Delay</small>
              <strong>{flight.delayMinutes} min</strong>
            </div>
            <div>
              <small>Disruptions</small>
              <strong>
                {flight.isRerouted ? "Rerouted" : "No reroute reported"}
                {flight.isExtraFlight ? " · Extra service" : ""}
              </strong>
            </div>
            <div>
              <small>Coordinates</small>
              <strong>
                {state
                  ? `${state.latitude.toFixed(5)}, ${state.longitude.toFixed(5)}`
                  : "No position yet"}
              </strong>
            </div>
            <div>
              <small>Heading / vertical rate</small>
              <strong>
                {formatNumber(state?.trackDeg, "°")} /{" "}
                {formatNumber(state?.verticalRateFpm, "ft/min")}
              </strong>
            </div>
          </section>
          <div className="detail-layout">
            <div>
              <FlightMap
                liveConnected={status === "connected"}
                flights={state ? [view] : []}
                scheduleFlights={[view]}
                airports={airports}
                selectedId={selected}
                onSelect={setSelected}
              />
            </div>
            {state ? (
              <FlightCard
                flight={view}
                airports={airports}
                selected={selected === flightId}
                onSelect={() => setSelected(flightId)}
              />
            ) : (
              <p className="empty">This flight has no recorded position yet.</p>
            )}
          </div>
          <section className="schedule-comparison">
            <h2>Flight timing · UTC</h2>
            <table>
              <thead>
                <tr>
                  <th>Event</th>
                  <th>Scheduled</th>
                  <th>Reported actual / adjusted</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Departure</td>
                  <td>
                    {formatDate(Date.parse(flight.scheduledDepartureUtc))}
                  </td>
                  <td>
                    {formatDate(Date.parse(flight.actualDepartureUtc || ""))}
                  </td>
                </tr>
                <tr>
                  <td>Arrival</td>
                  <td>{formatDate(Date.parse(flight.scheduledArrivalUtc))}</td>
                  <td>
                    {formatDate(Date.parse(flight.actualArrivalUtc || ""))}
                  </td>
                </tr>
              </tbody>
            </table>
            <p className="note">
              The simulator supplies adjusted schedule times here; these are not
              confirmation of physical takeoff or landing.
            </p>
          </section>
          <section>
            <div className="section-heading">
              <h2>Recorded telemetry</h2>
              <span className="count">
                {points.length.toLocaleString()} observations
              </span>
            </div>
            {historyError && (
              <p role="alert" className="quality-note">
                History could not be refreshed. Showing cached measurements;
                retrying automatically.
              </p>
            )}
            <div className="chart-grid grid gap-4">
              <HistoryChart
                points={points}
                field="altitudeFt"
                title="Altitude"
                unit="ft"
              />
              <HistoryChart
                points={points}
                field="groundSpeedKt"
                title="Ground speed"
                unit="kt"
              />
              <HistoryChart
                points={points}
                field="verticalRateFpm"
                title="Vertical rate"
                unit="ft/min"
              />
            </div>
          </section>
          <p className="quality-note">
            60-second forecast unavailable: the simulator publishes one
            next-state observation, not a forecast horizon. The map shows
            recorded covered positions only.
          </p>
        </>
      )}
    </main>
  );
}
