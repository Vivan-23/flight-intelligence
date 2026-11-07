import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { mergeStates } from "../domain";
import {
  createFlightStateConnection,
  startDashboardConnection,
  type RealtimeStatus,
} from "../realtime";
import type { Airport, Flight, FlightState } from "../types";

/** One normalized state store and connection, scoped to the dashboard or one flight. */
export function useFlightData(flightId?: string) {
  const [flights, setFlights] = useState<Flight[]>([]);
  const [states, setStates] = useState<Record<string, FlightState>>({});
  const [airports, setAirports] = useState<Record<string, Airport>>({});
  const [status, setStatus] = useState<RealtimeStatus>("connecting");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [lastReceived, setLastReceived] = useState<number | null>(null);
  const [generation, setGeneration] = useState(0);
  const retry = useCallback(() => setGeneration((v) => v + 1), []);
  useEffect(() => {
    let active = true,
      loadingSnapshot = false;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    let pending: FlightState[] = [];
    const known = new Set<string>();
    const updateStatus = (value: RealtimeStatus) => {
      if (active) setStatus(value);
    };
    const load = async () => {
      if (!active || loadingSnapshot) return;
      loadingSnapshot = true;
      try {
        const [roster, snapshot, airportList] = await Promise.all([
          flightId ? api.flight(flightId).then((f) => [f]) : api.listFlights(),
          flightId
            ? api.state(flightId).then((s) => (s ? [s] : []))
            : api.listFlightStates(),
          api.listAirports(),
        ]);
        if (!active) return;
        setFlights(roster);
        roster.forEach((f) => known.add(f.flightId));
        setStates((current) => mergeStates(current, snapshot));
        setAirports(
          Object.fromEntries(airportList.map((a) => [a.icaoCode, a])),
        );
        setError(null);
      } catch (e) {
        if (active)
          setError(e instanceof Error ? e.message : "Backend unavailable");
      } finally {
        loadingSnapshot = false;
        if (active) setLoading(false);
      }
    };
    const connection = createFlightStateConnection({
      flightId,
      onState: (state) => {
        if (!active || (flightId && state.flightId !== flightId)) return;
        pending.push(state);
        setLastReceived(Date.now());
        if (!known.has(state.flightId)) void load();
      },
      onStatus: updateStatus,
      onReconnect: () => {
        void load();
      },
    });
    const flush = setInterval(() => {
      if (!active || !pending.length) return;
      const batch = pending;
      pending = [];
      setStates((current) => mergeStates(current, batch));
    }, 100);
    const scheduleRetry = () => {
      clearTimeout(retryTimer);
      if (active) retryTimer = setTimeout(() => void connect(), 5000);
    };
    const connect = async () => {
      if (!active) return;
      try {
        await startDashboardConnection(connection, updateStatus, flightId);
        if (active) await load();
        else await connection.stop();
      } catch {
        if (active) {
          updateStatus("offline");
          scheduleRetry();
        }
      }
    };
    connection.onclose(scheduleRetry);
    void load();
    void connect();
    return () => {
      active = false;
      pending = [];
      clearInterval(flush);
      clearTimeout(retryTimer);
      void connection.stop();
    };
  }, [flightId, generation]);
  return {
    flights,
    states,
    airports,
    status,
    error,
    loading,
    lastReceived,
    retry,
  };
}
