import type { Airport } from "./types";
export function formatNumber(value: number | null | undefined, unit: string) {
  return value == null ? "—" : `${Math.round(value).toLocaleString()} ${unit}`;
}
export function formatDate(value: number) {
  return Number.isFinite(value)
    ? new Date(value).toLocaleString("en-GB", {
        timeZone: "UTC",
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      })
    : "—";
}
export function formatDuration(minutes: number) {
  const rounded = Math.max(0, Math.round(minutes));
  return `${Math.floor(rounded / 60)}h ${rounded % 60}m`;
}
export function airportLocation(airport?: Airport) {
  if (!airport) return "";
  const city = airport.city || airport.name;
  const country = airport.country === "IN" ? "India" : airport.country;
  return [city, country].filter(Boolean).join(", ");
}
export function airportLabel(icao: string, airports: Record<string, Airport>) {
  const location = airportLocation(airports[icao]);
  return location ? `${icao} (${location})` : icao;
}
