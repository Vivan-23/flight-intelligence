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
/** Simulation time in India Standard Time, matching the sunrise/sunset label. */
export function formatIst(value: number) {
  return Number.isFinite(value)
    ? new Date(value).toLocaleString("en-GB", {
        timeZone: "Asia/Kolkata",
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

/** Formats flight duration with simulation time alongside actual real-world wall time (at 10x sim speed) */
export function formatRemainingTime(simMinutes: number) {
  const roundedSim = Math.max(0, Math.round(simMinutes));
  const realMinutes = Math.round(roundedSim / 10);
  const simStr = `${Math.floor(roundedSim / 60)}h ${roundedSim % 60}m`;
  if (realMinutes < 60) {
    return `${simStr} (~${realMinutes}m at target 10×)`;
  }
  const realH = Math.floor(realMinutes / 60);
  const realM = realMinutes % 60;
  return `${simStr} (~${realH}h ${realM}m at target 10×)`;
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
