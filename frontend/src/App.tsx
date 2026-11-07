import { useEffect, useMemo, useState } from "react";
import { useFlightData } from "./hooks/useFlightData";
import { formatDate } from "./formatters";
import type { FlightView } from "./types";
import FlightMap from "./FlightMap";
import "./styles.css";
import { SimulationControlPanel } from "./SimulationControlPanel";
import { FlightDetailPage } from "./FlightDetailPage";
import { FlightFilters } from "./FlightFilters";
import { FlightTable } from "./FlightTable";
import { emptyFilters, flightStatus, matchesFilters } from "./domain";
import { API_BASE_URL } from "./api";

function Dashboard() {
  const [pageHash, setPageHash] = useState(() => window.location.hash);
  useEffect(() => {
    const navigate = () => setPageHash(window.location.hash);
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  const mapOnly = pageHash === "#map";
  const {
    flights,
    states,
    airports,
    status,
    error,
    loading,
    retry,
    lastReceived,
  } = useFlightData();
  const [runPrefix, setRunPrefix] = useState("");
  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        const response = await fetch(
          `${API_BASE_URL}/api/simulation-control/status`,
          { signal: AbortSignal.timeout(5000) },
        );
        if (!response.ok) return;
        const run = (await response.json()) as { flightPrefix?: string };
        if (active && run.flightPrefix) setRunPrefix(run.flightPrefix);
      } catch {
        /* Preserve the last known run while the API reconnects. */
      }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), 10000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);
  const [filters, setFilters] = useState({ ...emptyFilters });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [wallTime, setWallTime] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setWallTime(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const scopedFlights = useMemo(
    () =>
      runPrefix
        ? flights.filter((f) => f.flightId.startsWith(runPrefix + "-"))
        : flights,
    [flights, runPrefix],
  );
  const views = useMemo<FlightView[]>(
    () =>
      scopedFlights.map((flight) => ({
        ...flight,
        state: states[flight.flightId],
      })),
    [scopedFlights, states],
  );
  const simulationTime = Math.max(
    0,
    ...views.map((view) => Date.parse(view.state?.timestampUtc || "") || 0),
  );
  const activeFlights = views.filter(
    (f) => flightStatus(f, simulationTime) === "Active",
  );
  const filtered = views.filter((f) =>
    matchesFilters(f, filters, simulationTime),
  );
  const visibleActive = filtered.filter(
    (f) => flightStatus(f, simulationTime) === "Active",
  );
  const mapFlights = filtered.filter((f) => Boolean(f.state));
  const streamQuiet =
    lastReceived !== null && wallTime.getTime() - lastReceived > 30000;
  if (loading)
    return (
      <main className="app-shell">
        <h1>Flight Intelligence</h1>
        <p className="empty" role="status">
          Connecting to live operations…
        </p>
      </main>
    );
  if (pageHash === "#control")
    return (
      <SimulationControlPanel
        flights={scopedFlights}
        airports={airports}
        onClose={() => {
          window.location.hash = "";
        }}
        onApplied={retry}
      />
    );
  if (mapOnly)
    return (
      <main className="map-page">
        <FlightMap
          liveConnected={status === "connected"}
          scheduleFlights={views}
          flights={mapFlights}
          airports={airports}
          selectedId={selectedId}
          onSelect={setSelectedId}
          filtersContent={
            <details className="sidebar-filters">
              <summary>Filter flights</summary>
              <FlightFilters
                value={filters}
                onChange={setFilters}
                flights={views}
                airports={airports}
              />
            </details>
          }
          fullPage
        />
        <nav className="map-toolbar" aria-label="Map navigation">
          <a href="#">← Dashboard</a>
          <a href="#control">Controls ⚙</a>
          <strong>India airspace</strong>
          <span>
            {activeFlights.length} active · {status} ·{" "}
            {simulationTime ? formatDate(simulationTime) + " UTC" : "Waiting"}
          </span>
        </nav>
        {(error || streamQuiet) && (
          <p className="map-error" role="alert">
            {error ||
              "No live observations for 30 seconds; showing last received positions."}
          </p>
        )}
      </main>
    );
  return (
    <main className="app-shell">
      <a className="open-map" href="#map">
        Open full-window map ↗
      </a>
      <a className="open-map" href="#control">
        Simulation controls ⚙
      </a>
      <header className="topbar">
        <div>
          <p className="eyebrow">OPERATIONS CONSOLE</p>
          <h1>Flight Intelligence</h1>
          <p className="subtitle">A live view of your simulated airspace</p>
        </div>
        <div className={`connection connection--${status}`}>
          <span aria-hidden="true" /> {status}
        </div>
      </header>
      <section className="overview">
        <div>
          <span className="overview__label">AIRBORNE NOW</span>
          <strong>{activeFlights.length}</strong>
          <small>of {scopedFlights.length} scheduled flights</small>
        </div>
        <div>
          <span className="overview__label">LOCAL TIME</span>
          <strong className="overview__clock">
            <time dateTime={wallTime.toISOString()}>
              {wallTime.toLocaleTimeString(undefined, {
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
              })}
            </time>
          </strong>
          <small>
            {wallTime.toLocaleDateString(undefined, {
              day: "numeric",
              month: "short",
              year: "numeric",
            })}
          </small>
        </div>
        <div>
          <span className="overview__label">SIMULATION TIME · UTC</span>
          <strong className="overview__clock">
            {simulationTime
              ? formatDate(simulationTime)
              : "Waiting for updates"}
          </strong>
          <small>Based on the latest received flight update</small>
        </div>
      </section>
      {error && (
        <div className="error-banner" role="alert">
          Unable to load flights: {error}
          <button onClick={retry}>Retry</button>
        </div>
      )}
      {streamQuiet && (
        <p className="quality-note" role="status">
          No live observations received for 30 seconds. Positions shown are the
          last received values.
        </p>
      )}
      <FlightFilters
        value={filters}
        onChange={setFilters}
        flights={views}
        airports={airports}
      />
      <section className="map-section">
        <div className="section-heading">
          <div>
            <p className="eyebrow">LIVE AIRSPACE</p>
            <h2>Flights over India</h2>
          </div>
          <span className="count">{activeFlights.length} airborne</span>
        </div>
        <p className="note">
          Select an aircraft on the map or a flight below to see its recorded
          covered path. Positions are simulated.
        </p>
        <FlightMap
          liveConnected={status === "connected"}
          scheduleFlights={views}
          flights={mapFlights}
          airports={airports}
          selectedId={selectedId}
          onSelect={setSelectedId}
        />
      </section>
      <div className="section-heading">
        <div>
          <p className="eyebrow">IN THE AIR</p>
          <h2>Active flights</h2>
        </div>
        <span className="count">{activeFlights.length} flights</span>
      </div>
      <p className="note">
        Journey progress is an estimate based on scheduled flight time, not
        distance flown.
      </p>
      <FlightTable
        flights={filtered}
        now={simulationTime}
        selectedId={selectedId}
        onSelect={setSelectedId}
      />
      {visibleActive.length === 0 && (
        <p className="empty" role="status">
          No active flights match the filters. Change status to explore
          scheduled or earlier flights.
        </p>
      )}
    </main>
  );
}
export default function App() {
  const match = window.location.pathname.match(/^\/flights\/([^/]+)\/?$/);
  return match ? (
    <FlightDetailPage flightId={decodeURIComponent(match[1])} />
  ) : (
    <Dashboard />
  );
}
