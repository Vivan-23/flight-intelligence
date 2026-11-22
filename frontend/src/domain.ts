import type { Airport, FlightState, FlightView } from "./types";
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
  if (!f.state || now - Date.parse(f.state.timestampUtc) > 60000)
    return now >= arrival ? "Arrival time passed" : "No recent position";
  if (now >= arrival) return "Delayed";
  return "Active";
}
/**
 * Only aircraft that are actually flying are drawn on the map. Landed,
 * cancelled and stale flights keep their last stored position (it is where
 * they finished), which would otherwise pile up as parked icons on the final
 * approach to busy airports. History mode draws recorded positions instead.
 */
export function isDrawnOnMap(f: FlightView, now: number) {
  return Boolean(f.state) && ["Active", "Delayed"].includes(flightStatus(f, now));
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
  Climbing: "#f4f4f5",
  Level: "#d4d4d8",
  Descending: "#fbbf24",
  Landing: "#fb923c",
  Delayed: "#f97316",
  Arrived: "#a1a1aa",
  Cancelled: "#f87171",
  Unknown: "#cbd5e1",
  "No position": "#94a3b8",
};
export type AirportGroup = 'domestic' | 'international' | 'north' | 'south' | 'east' | 'west';
const AIRPORT_REGIONS: Record<string, Exclude<AirportGroup, 'domestic' | 'international'>> = {
 VIDP:'north',VIJP:'north',VILK:'north',VIST:'north',VISM:'north',VIBY:'north',VIAR:'north',VISR:'north',VEBN:'north',VIAL:'north',
 VOBL:'south',VOHS:'south',VOMM:'south',VOTV:'south',VOML:'south',VOCI:'south',VOCL:'south',VOTR:'south',VABM:'south',VOBZ:'south',VOPC:'south',VOPB:'south',
 VECC:'east',VEBS:'east',VEPT:'east',VEGT:'east',VEGY:'east',VEDH:'east',VEPU:'east',VARP:'east',VABI:'east',VEAP:'east',VERC:'east',VEDO:'east',VEJH:'east',VEBD:'east',VEIM:'east',VEAT:'east',
 VIDN:'north',VILH:'north',VIJU:'north',VICG:'north',VIJO:'north',VIGR:'north',VAJB:'north',
 VOTP:'south',VOMD:'south',VOCB:'south',VOHB:'south',VOVZ:'south',
 VASU:'west',VAUD:'west',VAKP:'west',VANP:'west',
 VEMN:'east',VEBI:'east',
 VABB:'west',VAAH:'west',VOGO:'west',VAPO:'west',VABO:'west',VAID:'west',VAAU:'west',
};
export function airportCountryGroup(airport?: Airport): 'domestic' | 'international' | null {
 const country = airport?.country?.trim().toUpperCase();
 if (!country) return null;
 return country === 'IN' || country === 'INDIA' ? 'domestic' : 'international';
}
export function matchesAirportGroups(code:string, groups:AirportGroup[], chosen:string[], airports:Record<string, Airport>):boolean {
 if (!groups.length) return true;
 const country = airportCountryGroup(airports[code]);
 return groups.some(group => {
   if (group === 'domestic' || group === 'international') {
     if (country !== group) return false;
     const chosenInGroup = chosen.filter(id => airportCountryGroup(airports[id]) === group);
     return !chosenInGroup.length || chosenInGroup.includes(code);
   }
   return country === 'domestic' && AIRPORT_REGIONS[code] === group;
 });
}
export type Filters = {
  search: string;
  airline: string;
  origin: string;
  destination: string;
  phase: string;
  originGroups: AirportGroup[];
  destinationGroups: AirportGroup[];
  originAirports: string[];
  destinationAirports: string[];
  status: string;
};
export const emptyFilters: Filters = {
  search: "",
  airline: "",
  origin: "",
  destination: "",
  phase: "",
  originGroups: [], destinationGroups: [], originAirports: [], destinationAirports: [],
  status: "Active",
};
export function matchesFilters(f: FlightView, filters: Filters, now: number, airports: Record<string, Airport> = {}) {
  const search = filters.search.trim().toLowerCase();
  const status = flightStatus(f, now);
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
    matchesAirportGroups(f.originAirportIcao, filters.originGroups, filters.originAirports, airports) &&
    matchesAirportGroups(f.destinationAirportIcao, filters.destinationGroups, filters.destinationAirports, airports) &&
    // The default live view deliberately includes a late aircraft: it is
    // still airborne and must never disappear merely because it is delayed.
    (!filters.status || status === filters.status ||
      (filters.status === "Active" && status === "Delayed"))
  );
}
