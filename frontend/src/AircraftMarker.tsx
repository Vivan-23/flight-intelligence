import { useEffect, useMemo, useRef } from "react";
import { Marker, Tooltip, useMap } from "react-leaflet";
import { divIcon, DomUtil, type Marker as LeafletMarker } from "leaflet";
import type { FlightView } from "./types";
import { markerColors, motion } from "./domain";
import { AircraftMotion } from "./aircraftMotion";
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
  const map = useMap();
  const animator = useRef<AircraftMotion | null>(null);
  const initial = useRef<[number, number]>([state.latitude, state.longitude]);
  const heading = Number.isFinite(state.trackDeg) ? state.trackDeg : 0;
  const color = selected
    ? "#facc15"
    : markerColors[
        flight.status.toUpperCase() === "CANCELLED"
          ? "Cancelled"
          : ["ARRIVED", "LANDED", "COMPLETED"].includes(
                flight.status.toUpperCase(),
              )
            ? "Arrived"
            : motion(flight)
      ] || "#d4d4d8";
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
    const now = performance.now();
    if (!animator.current)
      animator.current = new AircraftMotion(
        { lat: state.latitude, lng: state.longitude },
        now,
      );
    animator.current.observe(
      {
        lat: state.latitude,
        lng: state.longitude,
        timestamp: Date.parse(state.timestampUtc),
        speed: state.groundSpeedKt,
        heading: state.trackDeg,
      },
      now,
    );
  }, [
    state.latitude,
    state.longitude,
    state.timestampUtc,
    state.groundSpeedKt,
    state.trackDeg,
  ]);
  const stopped = ["ARRIVED", "LANDED", "COMPLETED", "CANCELLED"].includes(
    flight.status.toUpperCase(),
  );
  useEffect(() => {
    const marker = ref.current as (LeafletMarker & { update(): LeafletMarker }) | null;
    if (!marker) return;
    // Leaflet rounds marker coordinates. Keep fractional screen coordinates
    // so subpixel movement remains visible at every zoom level.
    const originalUpdate = marker.update;
    marker.update = function () {
      originalUpdate.call(this);
      const element = this.getElement();
      if (element)
        DomUtil.setPosition(
          element,
          map.project(this.getLatLng()).subtract(map.getPixelOrigin()),
        );
      return this;
    };
    let frame = 0;
    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    const animate = (now: number) => {
      const controller = animator.current;
      if (controller) {
        const point = controller.step(now);
        marker.setLatLng([point.lat, point.lng]);
        const plane = marker
          .getElement()
          ?.querySelector<HTMLElement>(".aircraft-icon");
        if (plane)
          plane.style.transform = "rotate(" + controller.heading + "deg)";
      }
      frame = requestAnimationFrame(animate);
    };
    if (live && !stopped && !reduced) frame = requestAnimationFrame(animate);
    return () => {
      cancelAnimationFrame(frame);
      marker.update = originalUpdate;
    };
  }, [map, live, stopped]);
  useEffect(() => {
    if (
      stopped ||
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    )
      ref.current?.setLatLng([state.latitude, state.longitude]);
  }, [stopped, state.latitude, state.longitude]);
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
