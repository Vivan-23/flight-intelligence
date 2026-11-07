import { useEffect, useMemo, useState } from "react";
import { api, type HistoryRange } from "./api";
import type { Airport, Flight, FlightState, FlightView } from "./types";
import FlightMap from "./FlightMap";

const display = (ms: number) =>
  new Date(ms).toISOString().replace("T", " ").slice(0, 19) + " UTC";
export function HistoricalPage({
  flights,
  airports,
  loading,
  error,
}: {
  flights: Flight[];
  airports: Record<string, Airport>;
  loading: boolean;
  error: string | null;
}) {
  const [range, setRange] = useState<HistoryRange | null>(null);
  const [time, setTime] = useState<number | null>(null);
  const [states, setStates] = useState<FlightState[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [snapshotError, setSnapshotError] = useState<string | null>(null);
  const [waiting, setWaiting] = useState(false);
  const [speed, setSpeed] = useState(10);
  const first = range?.first ? Date.parse(range.first) : NaN;
  const last = range?.last ? Date.parse(range.last) : NaN;
  useEffect(() => {
    let active = true;
    api
      .historyRange()
      .then((r) => {
        if (active) {
          setRange(r);
          if (r.first) setTime(Date.parse(r.first));
        }
      })
      .catch(() => {
        if (active) setSnapshotError("Could not load the recorded date range.");
      });
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    if (!playing || waiting || time == null || !Number.isFinite(last)) return;
    const timer = window.setInterval(
      () =>
        setTime((t) => {
          if (t == null) return t;
          const next = Math.min(last, t + speed * 1000);
          if (next >= last) setPlaying(false);
          return next;
        }),
      1000,
    );
    return () => window.clearInterval(timer);
  }, [playing, last, speed, waiting]);
  useEffect(() => {
    if (time == null || !Number.isFinite(time)) return;
    let active = true;
    setWaiting(true);
    // Retain only observations valid for the selected 20-second window while loading.
    api
      .historySnapshot(new Date(time).toISOString())
      .then((result) => {
        if (active) {
          setStates(result.flights);
          setSnapshotError(null);
          setWaiting(false);
        }
      })
      .catch(() => {
        if (active) {
          setStates([]);
          setSnapshotError(
            "Could not load this snapshot. Try again or choose another time.",
          );
          setWaiting(false);
          setPlaying(false);
        }
      });
    return () => {
      active = false;
    };
  }, [time]);
  const views = useMemo<FlightView[]>(() => {
    const byId = new Map(flights.map((f) => [f.flightId, f]));
    return states.flatMap((state) => {
      const observed = Date.parse(state.timestampUtc);
      if (time == null || observed > time || observed < time - 20000) return [];
      const flight = byId.get(state.flightId);
      return flight ? [{ ...flight, state }] : [];
    });
  }, [flights, states, time]);
  const chooseTime = (value: number) => {
    if (
      !Number.isFinite(value) ||
      !Number.isFinite(first) ||
      !Number.isFinite(last)
    )
      return;
    setPlaying(false);
    setTime(Math.min(last, Math.max(first, value)));
  };
  const inputValue =
    time == null ? "" : new Date(time).toISOString().slice(0, 16);
  return (
    <main className="history-page">
      <header className="history-toolbar">
        <a href="/#map">← Live map</a>
        <div>
          <strong>Simulation history</strong>
          <small>Recorded positions · UTC</small>
        </div>
        <span>{views.length} flights recorded at this time</span>
      </header>
      <section className="history-controls" aria-label="Playback controls">
        <div className="history-controls__row">
          <button
            disabled={time == null || !Number.isFinite(first)}
            onClick={() => {
              setPlaying(false);
              setTime(first);
            }}
          >
            ⏮ Start
          </button>
          <button
            disabled={time == null || time >= last}
            onClick={() => setPlaying((v) => !v)}
          >
            {playing ? "Pause" : "Play"}
          </button>
          <label>
            Speed{" "}
            <select
              value={speed}
              onChange={(e) => setSpeed(Number(e.target.value))}
            >
              <option value={10}>10×</option>
              <option value={60}>60×</option>
              <option value={300}>300×</option>
            </select>
          </label>
          <label>
            Choose date and time (UTC)
            <input
              type="datetime-local"
              value={inputValue}
              onChange={(e) => {
                if (e.target.value)
                  chooseTime(Date.parse(e.target.value + "Z"));
              }}
            />
          </label>
          <output>{time == null ? "No saved history" : display(time)}</output>
        </div>
        {time != null && Number.isFinite(first) && Number.isFinite(last) && (
          <input
            className="history-slider"
            aria-label="Simulation history timeline"
            type="range"
            min={first}
            max={Math.max(first, last)}
            step={10000}
            value={time}
            onChange={(e) => chooseTime(Number(e.target.value))}
          />
        )}
        <p>
          Range: {Number.isFinite(first) ? display(first) : "—"} to{" "}
          {Number.isFinite(last) ? display(last) : "—"}. Flights appear only
          when a position was recorded within the previous 20 simulated seconds.
          Gaps and separate runs may have no data.
        </p>
      </section>
      {(snapshotError || error) && (
        <p className="history-alert" role="alert">
          {snapshotError || error}
        </p>
      )}
      {!loading &&
        !waiting &&
        !snapshotError &&
        time != null &&
        views.length === 0 && (
          <p className="history-empty" role="status">
            No flight positions recorded at this time.
          </p>
        )}
      {waiting && (
        <p className="history-empty" role="status">
          Loading recorded positions…
        </p>
      )}
      <div className="history-map">
        <FlightMap
          flights={views}
          scheduleFlights={flights}
          airports={airports}
          selectedId={selected}
          onSelect={setSelected}
          historicalAt={time ?? undefined}
          fullPage
        />
      </div>
    </main>
  );
}
