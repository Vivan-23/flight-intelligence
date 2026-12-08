import {
  Marker,
  MapContainer,
  Tooltip,
  useMap,
  useMapEvents,
} from "react-leaflet";
import { divIcon, type LatLngExpression } from "leaflet";
import { SpeedTrail, type TrailPoint } from "./SpeedTrail";

// Ultra-compact airport beacon dot (small, sleek, radar-style)
const airportIcon = divIcon({
  className: "airport-pin-wrapper",
  html: `
    <div class="airport-dot" title="Airport">
      <div class="airport-dot-inner"></div>
    </div>
  `,
  iconSize: [20, 20],
  iconAnchor: [10, 10],
});
import type { Airport, FlightView } from "./types";
import "leaflet/dist/leaflet.css";
import { useEffect, useState, useRef, type ReactNode } from "react";
import { api } from "./api";
import { AircraftMarker } from "./AircraftMarker";
import { AirportSchedule } from "./AirportSchedule";
import { FlightInspector } from "./FlightInspector";
import { SolarTiles } from "./SolarTiles";
import { motion as animate } from "framer-motion";

type Props = {
  filtersContent?: ReactNode;
  liveConnected?: boolean;
  scheduleFlights: FlightView[];
  flights: FlightView[];
  airports: Record<string, Airport>;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  fullPage?: boolean;
  simulationTime?: number;
  historyTime?: number;
  runPrefix?: string;
};

export default function FlightMap({
  filtersContent,
  liveConnected = true,
  scheduleFlights,
  flights,
  airports,
  selectedId,
  onSelect,
  fullPage = false,
  simulationTime = 0,
  historyTime,
  runPrefix = "",

}: Props) {
  const [airportId, setAirportId] = useState<string | null>(null);
  const [sidebarClosed, setSidebarClosed] = useState(false);
  const mapOnlyView = false;
  const [search, setSearch] = useState("");
  const [fitRequest, setFitRequest] = useState(0);
  const [solar,setSolar]=useState<{night:boolean;label:string}|null>(null);

  useEffect(() => {
    if (selectedId) setAirportId(null);
  }, [selectedId]);
  const selected = flights.find((flight) => flight.flightId === selectedId);
  const [trails, setTrails] = useState<Record<string, TrailPoint[]>>({});
  const [historyError, setHistoryError] = useState(false);
  useEffect(() => {
    if (!selectedId) return;
    let cancelled = false;
    let busy = false;
    const refresh = async () => {
      if (busy) return;
      busy = true;
      try {
        const history = await api.coveredPath(selectedId);
        if (cancelled) return;
        setHistoryError(false);
        setTrails((previous) => {
          const merged = new Map<number, TrailPoint>();
          for (const point of history) {
            const timestamp = Date.parse(point.timestampUtc);
            if (
              Number.isFinite(timestamp) &&
              Number.isFinite(point.latitude) &&
              Number.isFinite(point.longitude)
            )
              merged.set(timestamp, {
                timestamp,
                position: [point.latitude, point.longitude],
                speed: point.groundSpeedKt,
              });
          }
          for (const point of previous[selectedId] || [])
            merged.set(point.timestamp, point);
          return {
            ...previous,
            [selectedId]: [...merged.values()].sort(
              (a, b) => a.timestamp - b.timestamp,
            ),
          };
        });
      } catch {
        if (!cancelled) setHistoryError(true);
      } finally {
        busy = false;
      }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), 15000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [selectedId]);
  useEffect(() => {
    setTrails((previous) => {
      const next = { ...previous };
      const activeIds = new Set(flights.map((flight) => flight.flightId));
      for (const id of Object.keys(next))
        if (!activeIds.has(id)) delete next[id];
      for (const flight of flights) {
        const state = flight.state;
        if (
          !state ||
          !Number.isFinite(state.latitude) ||
          !Number.isFinite(state.longitude)
        )
          continue;
        const timestamp = Date.parse(state.timestampUtc);
        if (!Number.isFinite(timestamp)) continue;
        const points = next[flight.flightId] || [];
        if (points.length && points[points.length - 1].timestamp >= timestamp)
          continue;
        next[flight.flightId] = [
          ...points,
          {
            timestamp,
            position: [state.latitude, state.longitude] as LatLngExpression,
            speed: state.groundSpeedKt,
          },
        ];
      }
      return next;
    });
  }, [flights]);
  const selectedTrail = selected ? (trails[selected.flightId] || []).filter(point => !historyTime || point.timestamp <= historyTime) : [];
  const route = selected
    ? selectedTrail.map((point) => point.position)
    : [];
  const visibleFlights = flights.filter((f) =>
    [
      f.flightNumber,
      f.airlineName,
      f.originAirportIcao,
      f.destinationAirportIcao,
      airports[f.originAirportIcao]?.name,
      airports[f.destinationAirportIcao]?.name,
    ]
      .join(" ")
      .toLowerCase()
      .includes(search.toLowerCase()),
  );
  return (
    <div
      className={`map-frame${mapOnlyView ? " map-frame--only" : ""}${sidebarClosed ? " map-frame--collapsed" : ""}`}
    >
      {fullPage && !mapOnlyView && (
        <button
          className="sidebar-toggle"
          aria-label={
            sidebarClosed ? "Expand flight sidebar" : "Collapse flight sidebar"
          }
          aria-expanded={!sidebarClosed}
          onClick={() => setSidebarClosed((v) => !v)}
        >
          {sidebarClosed ? "›" : "‹"}
        </button>
      )}
      {fullPage && !mapOnlyView && !sidebarClosed && (
        <aside className="airspace-sidebar">
          <div className="sidebar-title">
            <span className="eyebrow">FLIGHT INTELLIGENCE</span>
            <h2>
              {historyTime ? 'Historical airspace' : 'Live airspace'} <small>{flights.length}</small>
            </h2>
          </div>
          {filtersContent}
          <input
            aria-label="Search map flights"
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search flight, city or airport"
          />
          <div className="airspace-list">
            {visibleFlights.map((f) => (
              <button
                key={f.flightId}
                className={
                  selectedId === f.flightId
                    ? "airspace-row is-selected"
                    : "airspace-row"
                }
                onClick={() => onSelect(f.flightId)}
              >
                <strong>
                  {f.flightNumber}
                  <small>{f.airlineName}</small>
                </strong>
                <span>
                  {airports[f.originAirportIcao]?.city ||
                    airports[f.originAirportIcao]?.name ||
                    f.originAirportIcao}{" "}
                  →{" "}
                  {airports[f.destinationAirportIcao]?.city ||
                    airports[f.destinationAirportIcao]?.name ||
                    f.destinationAirportIcao}
                </span>
                <small>
                  {Math.round(f.state?.altitudeFt || 0).toLocaleString()} ft ·{" "}
                  {Math.round(f.state?.groundSpeedKt || 0)} kt
                </small>
              </button>
            ))}
            {visibleFlights.length === 0 && (
              <p className="note">No matching active flights.</p>
            )}
          </div>
        </aside>
      )}
      <MapContainer
        center={[22.5, 79]}
        zoom={5}
        scrollWheelZoom={fullPage}
        zoomSnap={0.5}
        zoomDelta={0.5}
        wheelPxPerZoomLevel={100}
        className="flight-map"
        aria-label="Map of simulated flights and airports"
      >
        <MapViewport
          selectedId={selectedId}
          flights={flights}
          fitRequest={fitRequest}
          mapOnlyView={mapOnlyView || sidebarClosed}
          onClear={() => {
            onSelect(null);
            setAirportId(null);
          }}
        />
        <SolarTiles simulationTime={simulationTime} onSolarChange={setSolar} />
        {Object.values(airports)
            .filter(
              (airport) =>
                Number.isFinite(airport.latitude) &&
                Number.isFinite(airport.longitude),
            )
            .map((airport) => (
              <Marker
                bubblingMouseEvents={false}
                eventHandlers={{
                  click: () => {
                    onSelect(null);
                    setAirportId(airport.icaoCode);
                  },
                }}
                key={airport.icaoCode}
                position={[airport.latitude, airport.longitude]}
                icon={airportIcon}
                title={`${airport.name} (${airport.icaoCode})`}
              >
                <Tooltip direction="top">
                  {airport.icaoCode} · {airport.city || airport.name}
                </Tooltip>
              </Marker>
            ))}
        {route.length > 1 && (
          <SpeedTrail
            points={selectedTrail}
          />
        )}
        {flights
          .filter(
            (f) =>
              f.state &&
              Number.isFinite(f.state.latitude) &&
              Number.isFinite(f.state.longitude),
          )
          .map((f) => (
            <AircraftMarker
              key={`${f.flightId}:${historyTime ?? 'live'}`}
              flight={f}
              live={liveConnected && !historyTime}
              selected={selectedId === f.flightId}
              onSelect={onSelect}
            />
          ))}
      </MapContainer>
      <div className="map-actions">
        <span className="solar-event" title={solar ? solar.label + " · central India" : "Sun time unavailable"} aria-label={solar ? solar.label + " · central India" : "Sun time unavailable"}>
          <svg className="solar-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <path d="M3 20h18M5.5 16h13M7 16a5 5 0 0 1 10 0M4 9l1.5 1.5M20 9l-1.5 1.5" />
            <animate.path initial={false} animate={{ d: solar?.night ? "M12 2v7M9.5 4.5 12 2l2.5 2.5" : "M12 2v7M9.5 6.5 12 9l2.5-2.5" }} transition={{ duration: 0.7, ease: "easeInOut" }}/>
          </svg>
          <span>{solar ? solar.label : "—"}</span>
        </span>
        <button onClick={() => setFitRequest((n) => n + 1)}>
          Fit active flights
        </button>
      </div>
      {airportId && airports[airportId] && (
        <AirportSchedule
          key={airportId}
          airport={airports[airportId]}
          airports={airports}
          flights={scheduleFlights}
          simulationTime={simulationTime}
          runPrefix={runPrefix}
          historyMode={historyTime !== undefined}
          onClose={() => setAirportId(null)}
        />
      )}
      {selected && (
        <FlightInspector
          flight={selected}
          airports={airports}
          points={route.length}
          firstPoint={selectedTrail[0]?.position}
        />
      )}
      <div className="map-key">
        <span>
          <i style={{ color: "#e4e4e7" }}>●</i> Climbing
        </span>
        <span>
          <i style={{ color: "#a1a1aa" }}>●</i> Level
        </span>
        <span>
          <i style={{ color: "#fbbf24" }}>●</i> Descending
        </span>
        <span>
          <i style={{ color: "#fb923c" }}>●</i> Landing
        </span>
        <span>
          <span className="key-airport-dot"></span>
          Airport
        </span>
        <span>
          <i className="key-speed" /> Recorded speed: yellow 0 → lime 225 →
          green 450+ kt
        </span>
        <span>Aircraft positions estimated between observations</span>
        {historyError && <span>Could not load saved path; retrying...</span>}
      </div>
    </div>
  );
}

function MapViewport({
  selectedId,
  flights,
  fitRequest,
  mapOnlyView,
  onClear,
}: {
  selectedId: string | null;
  flights: FlightView[];
  fitRequest: number;
  mapOnlyView: boolean;
  onClear: () => void;
}) {
  const map = useMap();
  const focused = useRef<string | null>(null);
  useMapEvents({
    click: onClear,
  });
  useEffect(() => {
    map.invalidateSize({ pan: false });
  }, [mapOnlyView, map]);
  useEffect(() => {
    if (!selectedId) {
      focused.current = null;
      return;
    }
    const flight = flights.find((f) => f.flightId === selectedId);
    if (flight?.state && focused.current !== selectedId) {
      focused.current = selectedId;
      map.flyTo(
        [flight.state.latitude, flight.state.longitude],
        Math.max(map.getZoom(), 6),
        {
          duration: 0.6,
          animate: !window.matchMedia("(prefers-reduced-motion: reduce)")
            .matches,
        },
      );
    }
  }, [selectedId, flights, map]);
  useEffect(() => {
    if (!fitRequest) return;
    const points = flights.flatMap((f) =>
      f.state
        ? [[f.state.latitude, f.state.longitude] as [number, number]]
        : [],
    );
    if (points.length) map.fitBounds(points, { padding: [55, 55], maxZoom: 8 });
  }, [fitRequest, map]);
  return null;
}
