import { useEffect, useMemo, useRef } from "react";
import { Marker, Tooltip } from "react-leaflet";
import { divIcon, type Marker as LeafletMarker } from "leaflet";
import type { FlightView } from "./types";
import { markerColors, motion } from "./domain";
import {
  displayPosition,
  segmentDuration,
} from "./motionDisplay";
/** Animate to each received position without changing the saved observations. */
export function AircraftMarker({
  flight,
  selected,
  onSelect,
  live = true,
}: {
  flight: FlightView;
  selected: boolean;
  onSelect: (id: string) => void;
  live?: boolean;
}) {
  const state = flight.state!;
  const ref = useRef<LeafletMarker>(null);
  const arrivals = useRef<number[]>([]);
  const previousArrival = useRef<number | null>(null);
  const previousTimestamp = useRef<string | null>(null);
  const previousObserved = useRef<{ lat: number; lng: number } | null>(null);
  const initial = useRef<[number, number]>([state.latitude, state.longitude]);
  const heading = Number.isFinite(state.trackDeg) ? state.trackDeg : 0;
  const color = selected
    ? "#fde68a"
    : markerColors[
        flight.status.toUpperCase() === "CANCELLED"
          ? "Cancelled"
          : ["ARRIVED", "LANDED", "COMPLETED"].includes(
                flight.status.toUpperCase(),
              )
            ? "Arrived"
            : motion(flight)
      ] || "#5eead4";
  const icon = useMemo(
    () =>
      divIcon({
        className: "aircraft-icon-wrapper",
        html: `<div class="aircraft-icon" style="color:${color};transform:rotate(${heading}deg)"><svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true"><path fill="currentColor" stroke="#102438" stroke-width="0.8" d="M16 2 C14.5 2 14 4 14 6 L14 12 L3 19 L3 22 L14 18 L14 25 L10 28 L10 30 L16 28 L22 30 L22 28 L18 25 L18 18 L29 22 L29 19 L18 12 L18 6 C18 4 17.5 2 16 2 Z"/></svg></div>`,
        iconSize: [32, 32],
        iconAnchor: [16, 16],
      }),
    [heading, color],
  );
  useEffect(() => {
    const marker = ref.current;
    if (!marker) return;
    const now = performance.now();
    const target = { lat: state.latitude, lng: state.longitude };
    const from = marker.getLatLng();
    const isNew = previousTimestamp.current !== state.timestampUtc;
    const priorTarget = isNew ? previousObserved.current : null;
    if (isNew) {
      previousObserved.current = target;
      if (previousArrival.current !== null) {
        const gap = (now - previousArrival.current) / 1000;
        if (gap > 0 && gap < 120)
          arrivals.current = [...arrivals.current, gap].slice(-8);
      }
      previousArrival.current = now;
      previousTimestamp.current = state.timestampUtc;
    }
    if (!live) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      marker.setLatLng([target.lat, target.lng]);
      return;
    }
    // Begin at the current on-screen position, even when a new observation
    // arrives before the previous transition completes.
    const duration = segmentDuration(arrivals.current);
    let frame = 0;
    const animate = (clock: number) => {
      const elapsed = Math.max(0, clock - now);
      const point = displayPosition(
        from,
        target,
        elapsed,
        duration,
        state.groundSpeedKt,
        state.trackDeg,
        priorTarget,
      );
      marker.setLatLng([point.lat, point.lng]);
      frame = requestAnimationFrame(animate);
    };
    frame = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(frame);
  }, [
    state.latitude,
    state.longitude,
    state.timestampUtc,
    state.groundSpeedKt,
    state.trackDeg,
    live,
  ]);
  return (
    <Marker
      ref={ref}
      position={initial.current}
      icon={icon}
      title={`${flight.flightNumber}: ${flight.originAirportIcao} to ${flight.destinationAirportIcao}`}
      bubblingMouseEvents={false}
      eventHandlers={{ click: () => onSelect(flight.flightId) }}
    >
      <Tooltip direction="top" offset={[0, -12]}>
        {flight.flightNumber} · {flight.originAirportIcao} →{" "}
        {flight.destinationAirportIcao}
      </Tooltip>
    </Marker>
  );
}
