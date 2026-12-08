import { useCallback, useEffect, useState } from "react";
import { api, API_BASE_URL } from "../api";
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
    let unknownFlightRefreshTimer: ReturnType<typeof setTimeout> | undefined;
    let pending: FlightState[] = [];
    const known = new Set<string>();
    const updateStatus = (value: RealtimeStatus) => {
      if (active) setStatus(value);
    };
    const load = async () => {
      if (!active || loadingSnapshot) return;
      loadingSnapshot = true;
      try {
        let runPrefix: string | undefined;
        if (!flightId) {
          try {
            const response = await fetch(`${API_BASE_URL}/api/simulation-control/status`, {signal: AbortSignal.timeout(5000)});
            if (response.ok) runPrefix = (await response.json()).flightPrefix || undefined;
          } catch { /* Fall back to the unfiltered snapshot if controls are unavailable. */ }
        }
        const [dashboardSnapshot, airportList] = await Promise.all([
          flightId
            ? Promise.all([api.flight(flightId).then((f) => [f]), api.state(flightId).then((s) => (s ? [s] : []))])
            : api.liveSnapshot(runPrefix).then((snapshot) => [snapshot.flights, snapshot.states] as const),
          api.listAirports(),
        ]);
        const [roster, snapshot] = dashboardSnapshot;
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
        if (!known.has(state.flightId)) {
          // One state event can arrive for each new departure. Batch their
          // metadata refresh instead of launching a full request per event.
          known.add(state.flightId);
          if (!unknownFlightRefreshTimer) {
            unknownFlightRefreshTimer = setTimeout(() => {
              unknownFlightRefreshTimer = undefined;
              void load();
            }, 500);
          }
        }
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
      clearTimeout(unknownFlightRefreshTimer);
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
