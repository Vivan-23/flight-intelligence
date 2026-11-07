import { useEffect, useMemo, useRef } from "react";
import { Marker, Tooltip } from "react-leaflet";
import { divIcon, type Marker as LeafletMarker } from "leaflet";
import type { FlightView } from "./types";
import { markerColors, motion } from "./domain";
/** Animate only between received observations; never extrapolate predictions. */
export function AircraftMarker({
  flight,
  selected,
  onSelect,
}: {
  flight: FlightView;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  const state = flight.state!;
  const ref = useRef<LeafletMarker>(null);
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
    const from = marker.getLatLng();
    const target: [number, number] = [state.latitude, state.longitude];
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      marker.setLatLng(target);
      return;
    }
    const start = performance.now();
    let frame = 0;
    const animate = (now: number) => {
      const t = Math.min(1, (now - start) / 350);
      marker.setLatLng([
        from.lat + (target[0] - from.lat) * t,
        from.lng + (target[1] - from.lng) * t,
      ]);
      if (t < 1) frame = requestAnimationFrame(animate);
    };
    frame = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(frame);
  }, [state.latitude, state.longitude]);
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
