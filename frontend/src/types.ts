export type Flight = {
  flightId: string;
  aircraftRegistration?: string | null;
  airlineName: string;
  flightNumber: string;
  originAirportIcao: string;
  destinationAirportIcao: string;
  scheduledDepartureUtc: string;
  scheduledArrivalUtc: string;
  actualDepartureUtc?: string | null;
  actualArrivalUtc?: string | null;
  status: string;
  delayMinutes: number;
  isExtraFlight: boolean;
  isRerouted: boolean;
};
export type FlightState = {
  flightId: string;
  timestampUtc: string;
  latitude: number;
  longitude: number;
  altitudeFt: number | null;
  groundSpeedKt: number | null;
  verticalRateFpm: number | null;
  trackDeg: number | null;
  accelerationKtPerSec: number | null;
  turnRateDegPerSec: number | null;
  phase: string;
};
export type PagedResult<T> = {
  items: T[];
  totalCount: number;
  page: number;
  pageSize: number;
  totalPages: number;
};
export type FlightView = Flight & { state?: FlightState };
export type Airport = {
  icaoCode: string;
  timeZone?: string | null;
  name: string;
  city?: string | null;
  country?: string | null;
  latitude: number;
  longitude: number;
};
