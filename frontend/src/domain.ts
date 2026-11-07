import type { FlightState, FlightView } from "./types";
export function validState(s: FlightState) {
  return (
    Boolean(s.flightId) &&
    Number.isFinite(Date.parse(s.timestampUtc)) &&
    Number.isFinite(s.latitude) &&
    Number.isFinite(s.longitude) &&
    Math.abs(s.latitude) <= 90 &&
    Math.abs(s.longitude) <= 180
  );
}
export function mergeStates(
  current: Record<string, FlightState>,
  incoming: FlightState[],
) {
  let next = current;
  for (const state of incoming) {
    if (
      !validState(state) ||
      (next[state.flightId] &&
        Date.parse(next[state.flightId].timestampUtc) >=
          Date.parse(state.timestampUtc))
    )
      continue;
    if (next === current) next = { ...current };
    next[state.flightId] = state;
  }
  return next;
}
export function flightStatus(f: FlightView, now: number) {
  const status = f.status.toUpperCase();
  if (status === "CANCELLED") return "Cancelled";
  if (["ARRIVED", "LANDED", "COMPLETED"].includes(status)) return "Arrived";
  const departure = Date.parse(f.actualDepartureUtc || f.scheduledDepartureUtc);
  const arrival = Date.parse(f.actualArrivalUtc || f.scheduledArrivalUtc);
  if (!now || now < departure) return "Scheduled";
  if (now >= arrival) return "Arrival time passed";
  if (!f.state || now - Date.parse(f.state.timestampUtc) > 60000)
    return "No recent position";
  return "Active";
}
export function motion(f: FlightView) {
  if (!f.state) return "No position";
  const rate = f.state.verticalRateFpm;
  if (rate == null) return "Unknown";
  return rate > 300
    ? "Climbing"
    : rate < -300
      ? (f.state.altitudeFt ?? Infinity) < 3000
        ? "Landing"
        : "Descending"
      : "Level";
}
export const markerColors: Record<string, string> = {
  Scheduled: "#94a3b8",
  Climbing: "#60a5fa",
  Level: "#5eead4",
  Descending: "#fbbf24",
  Landing: "#fb923c",
  Arrived: "#a78bfa",
  Cancelled: "#f87171",
  Unknown: "#cbd5e1",
  "No position": "#94a3b8",
};
export type Filters = {
  search: string;
  airline: string;
  origin: string;
  destination: string;
  phase: string;
  status: string;
};
export const emptyFilters: Filters = {
  search: "",
  airline: "",
  origin: "",
  destination: "",
  phase: "",
  status: "Active",
};
export function matchesFilters(f: FlightView, filters: Filters, now: number) {
  const search = filters.search.trim().toLowerCase();
  return (
    (!search ||
      [
        f.flightId,
        f.flightNumber,
        f.airlineName,
        f.originAirportIcao,
        f.destinationAirportIcao,
      ]
        .join(" ")
        .toLowerCase()
        .includes(search)) &&
    (!filters.airline || f.airlineName === filters.airline) &&
    (!filters.origin || f.originAirportIcao === filters.origin) &&
    (!filters.destination ||
      f.destinationAirportIcao === filters.destination) &&
    (!filters.phase || f.state?.phase === filters.phase) &&
    (!filters.status || flightStatus(f, now) === filters.status)
  );
}
