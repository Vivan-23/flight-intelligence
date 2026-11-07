import {
  CircleMarker,
  MapContainer,
  Polyline,
  TileLayer,
  Tooltip,
  useMap,
  useMapEvents,
} from "react-leaflet";
import { type LatLngExpression } from "leaflet";
import type { Airport, FlightView } from "./types";
import "leaflet/dist/leaflet.css";
import { useEffect, useState, useRef, type ReactNode } from "react";
import { api } from "./api";
import { AircraftMarker } from "./AircraftMarker";
import { AirportSchedule } from "./AirportSchedule";
import { FlightInspector } from "./FlightInspector";

type Props = {
  filtersContent?: ReactNode;
  historicalAt?: number;
  liveConnected?: boolean;
  scheduleFlights: FlightView[];
  flights: FlightView[];
  airports: Record<string, Airport>;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  fullPage?: boolean;
};

export default function FlightMap({
  filtersContent,
  historicalAt,
  liveConnected = true,
  scheduleFlights,
  flights,
  airports,
  selectedId,
  onSelect,
  fullPage = false,
}: Props) {
  const [airportId, setAirportId] = useState<string | null>(null);
  const [sidebarClosed, setSidebarClosed] = useState(false);
  const [mapOnlyView, setMapOnlyView] = useState(false);
  const [search, setSearch] = useState("");
  const [fitRequest, setFitRequest] = useState(0);
  useEffect(() => {
    if (selectedId) setAirportId(null);
  }, [selectedId]);
  const selected = flights.find((flight) => flight.flightId === selectedId);
  const [trails, setTrails] = useState<
    Record<string, { timestamp: number; position: LatLngExpression }[]>
  >({});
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
          const merged = new Map<
            number,
            { timestamp: number; position: LatLngExpression }
          >();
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
      if (historicalAt == null)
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
          },
        ];
      }
      return next;
    });
  }, [flights, historicalAt]);
  const route = selected
    ? (trails[selected.flightId] || [])
        .filter(
          (point) => historicalAt == null || point.timestamp <= historicalAt,
        )
        .map((point) => point.position)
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
              Live airspace <small>{flights.length}</small>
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
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {Object.values(airports)
          .filter(
            (airport) =>
              Number.isFinite(airport.latitude) &&
              Number.isFinite(airport.longitude),
          )
          .map((airport) => (
            <CircleMarker
              bubblingMouseEvents={false}
              eventHandlers={{
                click: () => {
                  onSelect(null);
                  setAirportId(airport.icaoCode);
                },
              }}
              key={airport.icaoCode}
              center={[airport.latitude, airport.longitude]}
              radius={4}
              pathOptions={{
                color: "#84c8e0",
                fillColor: "#0e293d",
                fillOpacity: 1,
                weight: 1.5,
              }}
            >
              <Tooltip direction="top">
                {airport.icaoCode} · {airport.city || airport.name}
              </Tooltip>
            </CircleMarker>
          ))}
        {route.length > 1 && (
          <Polyline
            positions={route}
            pathOptions={{ color: "#75d8ef", weight: 3, opacity: 0.9 }}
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
              key={f.flightId}
              flight={f}
              live={historicalAt == null && liveConnected}
              selected={selectedId === f.flightId}
              onSelect={onSelect}
            />
          ))}
      </MapContainer>
      <div className="map-actions">
        {fullPage && (
          <button
            aria-pressed={mapOnlyView}
            onClick={() => {
              setMapOnlyView((value) => !value);
              onSelect(null);
              setAirportId(null);
            }}
          >
            {mapOnlyView ? "Show panels" : "Map only"}
          </button>
        )}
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
          onClose={() => setAirportId(null)}
        />
      )}
      {selected && (
        <FlightInspector
          flight={selected}
          airports={airports}
          points={route.length}
          firstPoint={(trails[selected.flightId] || [])[0]?.position}
        />
      )}
      <div className="map-key">
        <span>
          <i style={{ color: "#60a5fa" }}>●</i> Climbing
        </span>
        <span>
          <i style={{ color: "#5eead4" }}>●</i> Level
        </span>
        <span>
          <i style={{ color: "#fbbf24" }}>●</i> Descending
        </span>
        <span>
          <i style={{ color: "#fb923c" }}>●</i> Landing
        </span>
        <span>
          <i className="key-airport" /> Airport
        </span>
        <span>
          <i className="key-route" /> Recorded covered path
        </span>
        {historicalAt == null && (
          <span>Aircraft positions smoothed between updates</span>
        )}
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
  useMapEvents({ click: onClear });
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
