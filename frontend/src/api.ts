import type { Airport, Flight, FlightState, PagedResult } from "./types";

// Production traffic reaches the API through the public gateway on the same
// origin.  Developers can still point Vite at a separately running API with
// VITE_API_BASE_URL when needed.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";
export class ApiError extends Error {
  constructor(public status: number) {
    super(`Request failed (${status})`);
  }
}
async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) throw new ApiError(response.status);
  return response.json() as Promise<T>;
}

async function getAllPages<T>(path: string, runPrefix?: string): Promise<T[]> {
  const prefix=runPrefix ? `&runPrefix=${encodeURIComponent(runPrefix)}` : "";
  const first = await get<PagedResult<T>>(`${path}?page=1&pageSize=100${prefix}`);
  if (first.totalPages <= 1) return first.items;
  const items = [...first.items];
  // Bound and pace concurrent requests. The gateway deliberately rate-limits
  // each client, while a live run can contain thousands of scheduled flights.
  // Four pages per batch keeps loading efficient; the pause lets the flight
  // and state catalogues load together without appearing abusive.
  for (let page = 2; page <= first.totalPages; page += 4) {
    const pages = await Promise.all(
      Array.from({ length: Math.min(4, first.totalPages - page + 1) }, (_, i) =>
        get<PagedResult<T>>(`${path}?page=${page + i}&pageSize=100${prefix}`),
      ),
    );
    items.push(...pages.flatMap((result) => result.items));
    if (page + 4 <= first.totalPages) {
      await new Promise<void>((resolve) => window.setTimeout(resolve, 350));
    }
  }
  return items;
}
export type CoveredPoint = {
  timestampUtc: string;
  latitude: number;
  longitude: number;
  altitudeFt?: number | null;
  groundSpeedKt?: number | null;
  verticalRateFpm?: number | null;
};
export type LiveFlightSnapshot = {
  asOfUtc: string | null;
  flights: Flight[];
  states: FlightState[];
};
export type AirportTimetable = { departures: Flight[]; arrivals: Flight[] };
type TimetableEntry = { data: AirportTimetable; fetchedAt: number };
const timetableCache = new Map<string, TimetableEntry>();
const timetableRequests = new Map<string, Promise<AirportTimetable>>();
const timetableKey = (icao: string, date: string, prefix: string) => `${prefix}|${icao}|${date}`;
export function cachedAirportTimetable(icao: string, date: string, prefix: string) {
  return timetableCache.get(timetableKey(icao, date, prefix))?.data;
}
export function airportTimetable(icao: string, date: string, prefix: string, refresh = false): Promise<AirportTimetable> {
  const key = timetableKey(icao, date, prefix);
  const cached = timetableCache.get(key);
  if (!refresh && cached && Date.now() - cached.fetchedAt < 120_000) return Promise.resolve(cached.data);
  const pending = timetableRequests.get(key);
  if (pending) return pending;
  const params = new URLSearchParams({date, runPrefix: prefix});
  const request = get<AirportTimetable>(`/api/flights/airport-schedule/${encodeURIComponent(icao)}?${params}`)
    .then(data => {
      timetableCache.delete(key);
      timetableCache.set(key, {data, fetchedAt: Date.now()});
      if (timetableCache.size > 500) {
        const oldest = timetableCache.keys().next().value;
        if (oldest) timetableCache.delete(oldest);
      }
      return data;
    })
    .finally(() => timetableRequests.delete(key));
  timetableRequests.set(key, request);
  return request;
}
export const api = {
  flight: (id: string) => get<Flight>(`/api/flights/${encodeURIComponent(id)}`),
  state: async (id: string) => {
    try {
      return await get<FlightState>(
        `/api/flight-states/${encodeURIComponent(id)}`,
      );
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  },
  coveredPath: (id: string) =>
    get<CoveredPoint[]>(
      `/api/flight-trajectory-points/flight/${encodeURIComponent(id)}/covered-path`,
    ),
  listFlights: (runPrefix?: string) => getAllPages<Flight>("/api/flights", runPrefix),
  listFlightStates: (runPrefix?: string) => getAllPages<FlightState>("/api/flight-states", runPrefix),
  liveSnapshot: (runPrefix?: string) =>
    get<LiveFlightSnapshot>(`/api/flight-states/live-snapshot${runPrefix ? `?runPrefix=${encodeURIComponent(runPrefix)}` : ""}`),
  listAirports: () => getAllPages<Airport>("/api/airports"),
};
export { API_BASE_URL };
