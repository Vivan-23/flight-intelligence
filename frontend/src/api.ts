import type { Airport, Flight, FlightState, PagedResult } from "./types";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8080";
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

async function getAllPages<T>(path: string): Promise<T[]> {
  const first = await get<PagedResult<T>>(`${path}?page=1&pageSize=100`);
  if (first.totalPages <= 1) return first.items;
  const items = [...first.items];
  // Bound concurrent page requests as historical weeks accumulate.
  for (let page = 2; page <= first.totalPages; page += 4) {
    const pages = await Promise.all(
      Array.from({ length: Math.min(4, first.totalPages - page + 1) }, (_, i) =>
        get<PagedResult<T>>(`${path}?page=${page + i}&pageSize=100`),
      ),
    );
    items.push(...pages.flatMap((result) => result.items));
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
export type HistoryRange = { first: string | null; last: string | null };
export type HistorySnapshot = {
  at: string;
  lookbackSeconds: number;
  flights: FlightState[];
};
export const api = {
  historyRange: () =>
    get<HistoryRange>("/api/flight-trajectory-points/history/range"),
  historySnapshot: (at: string) =>
    get<HistorySnapshot>(
      `/api/flight-trajectory-points/history/snapshot?at=${encodeURIComponent(at)}`,
    ),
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
  listFlights: () => getAllPages<Flight>("/api/flights"),
  listFlightStates: () => getAllPages<FlightState>("/api/flight-states"),
  listAirports: () => getAllPages<Airport>("/api/airports"),
};
export { API_BASE_URL };
