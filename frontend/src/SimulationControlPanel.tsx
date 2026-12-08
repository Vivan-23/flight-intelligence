import { useEffect, useMemo, useRef, useState } from "react";
import type { Airport, Flight } from "./types";
import { API_BASE_URL, api } from "./api";

type Status = {
  online: boolean;
  runId?: string;
  simulationTime?: string;
  heartbeatAt?: string;
  flightPrefix?: string;
  trafficMin?: number | null;
  trafficMax?: number | null;
  airborne?: number | null;
};
export const MAX_TRAFFIC_TARGET = 900;
/** Validation shared by the form and its tests. */
export function trafficRangeError(min: number, max: number): string | null {
  if (!Number.isInteger(min) || !Number.isInteger(max)) return "Use whole numbers.";
  if (min < 0 || max < 1) return "Minimum must be 0 or more and maximum at least 1.";
  if (min > max) return "Minimum cannot be greater than maximum.";
  if (max > MAX_TRAFFIC_TARGET) return `Maximum is ${MAX_TRAFFIC_TARGET} aircraft.`;
  return null;
}
export function TrafficRangeCard({
  status,
  send,
}: {
  status: Status;
  send: (payload: Record<string, unknown>) => Promise<void>;
}) {
  const [min, setMin] = useState(status.trafficMin ?? 100);
  const [max, setMax] = useState(status.trafficMax ?? 125);
  const [busy, setBusy] = useState(false);
  const problem = trafficRangeError(min, max);
  const active = status.trafficMax != null;
  const airborne = status.airborne ?? null;
  const inRange =
    active && airborne != null && airborne >= (status.trafficMin ?? 0) && airborne <= status.trafficMax!;
  const submit = async (payload: Record<string, unknown>) => {
    setBusy(true);
    try {
      await send(payload);
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="control-card traffic-card" aria-label="Airborne traffic range">
      <h2>Airborne traffic</h2>
      <p className="traffic-now" role="status">
        <strong>{airborne ?? "—"}</strong> aircraft airborne
        {active ? (
          <span className={inRange ? "traffic-ok" : "traffic-adjusting"}>
            {" "}· target {status.trafficMin}–{status.trafficMax}
            {inRange ? " (in range)" : " (adjusting)"}
          </span>
        ) : (
          <span> · following the schedule</span>
        )}
      </p>
      <form
        className="control-form traffic-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!problem) void submit({ enabled: true, min, max });
        }}
      >
        <label>
          Minimum
          <input type="number" min={0} max={MAX_TRAFFIC_TARGET} step={1} value={min}
            onChange={(e) => setMin(Number(e.target.value))} />
        </label>
        <label>
          Maximum
          <input type="number" min={1} max={MAX_TRAFFIC_TARGET} step={1} value={max}
            onChange={(e) => setMax(Number(e.target.value))} />
        </label>
        <button className="primary-button" disabled={busy || !status.online || Boolean(problem)}>
          Apply range
        </button>
        {active && (
          <button type="button" className="secondary-button" disabled={busy || !status.online}
            onClick={() => void submit({ enabled: false })}>
            Follow schedule
          </button>
        )}
      </form>
      {problem && <p className="quality-note" role="alert">{problem}</p>}
      <small>
        Above the maximum, departing flights wait on the ground; below the minimum,
        extra India-related flights are added. Aircraft already flying are never changed.
      </small>
    </section>
  );
}
type Command = {
  id: string;
  runId: string;
  kind: string;
  status: string;
  message?: string;
  createdAt: string;
};
type WeeklyEvent = {
  type?: string;
  name?: string;
  airport?: string;
  day?: number;
  severity?: number;
  flight_id?: string;
};
export function parseAddedFlight(message: string | undefined) {
  if (!message) return null;
  const match=message.match(/^Added\s+(\S+)\s+\((\w+)\s*→\s*(\w+)\);\s*departure\s+(\S+)\s+simulation time(?:\s*\(route wait:\s*(\d+)\s*min\))?\.?$/i);
  if (!match || !Number.isFinite(Date.parse(match[4]))) return null;
  return {number:match[1],origin:match[2],destination:match[3],departure:match[4],wait:match[5]===undefined?null:Number(match[5])};
}
function readableWait(minutes:number) {const hours=Math.floor(minutes/60),rest=minutes%60;return [hours?hours+'h':null,rest?rest+'m':null].filter(Boolean).join(' ')||'0m';}
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(
    `${API_BASE_URL}/api/simulation-control${path}`,
    { ...init, signal: AbortSignal.timeout(10000) },
  );
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = body.message || message;
    } catch {
      /* leave HTTP message */
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}
export function SimulationControlPanel({
  flights,
  airports,
  onClose,
  onApplied,
  airborne,
}: {
  flights: Flight[];
  airports: Record<string, Airport>;
  onClose: () => void;
  onApplied: () => void;
  airborne: number | null;
}) {
  const seen = useRef(new Set<string>());
  const [controlAirports, setControlAirports] = useState<
    Record<string, Airport>
  >({});
  const [status, setStatus] = useState<Status>({ online: false });
  const [commands, setCommands] = useState<Command[]>([]);
  const [weekly, setWeekly] = useState<WeeklyEvent[]>([]);
  const [weeklyPage, setWeeklyPage] = useState(1);
  const [weeklyTotalPages, setWeeklyTotalPages] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [mode, setMode] = useState<"flight" | "event">("flight");
  const [origin, setOrigin] = useState("VIDP"),
    [destination, setDestination] = useState("VABB"),
    [airline, setAirline] = useState("AI"),
    [number, setNumber] = useState("AI1001"),
    [departure, setDeparture] = useState(10);
  const [kind, setKind] = useState<
      "delay_flight" | "cancel_flight" | "airport_weather"
    >("delay_flight"),
    [flightId, setFlightId] = useState(""),
    [airport, setAirport] = useState("VIDP"),
    [weather, setWeather] = useState("FOG"),
    [delay, setDelay] = useState(30),
    [windowMinutes, setWindowMinutes] = useState(120);
  useEffect(() => {
    let active = true,
      busy = false;
    const load = async () => {
      if (busy) return;
      busy = true;
      try {
        const [s, c, w, latestAirports] = await Promise.all([
          request<Status>("/status"),
          request<Command[]>("/commands"),
          request<{ items: WeeklyEvent[]; totalPages: number }>(
            `/weekly-events?page=${weeklyPage}&pageSize=50`,
          ),
          api.listAirports(),
        ]);
        if (active) {
          setStatus(s);
          setCommands(c);
          setWeekly(w.items);
          setWeeklyTotalPages(w.totalPages);
          setControlAirports(
            Object.fromEntries(latestAirports.map((a) => [a.icaoCode, a])),
          );
          let refresh = false;
          for (const command of c) {
            if (
              command.runId === s.runId &&
              command.status === "APPLIED" &&
              !seen.current.has(command.id)
            ) {
              seen.current.add(command.id);
              refresh = true;
            }
          }
          if (refresh) onApplied();
          setError(null);
        }
      } catch (e) {
        if (active) {
          setStatus({ online: false });
          setError(
            e instanceof Error ? e.message : "Control service unavailable",
          );
        }
      } finally {
        busy = false;
      }
    };
    void load();
    const timer = setInterval(() => void load(), 5000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [onApplied, weeklyPage]);
  const candidates = useMemo(
    () =>
      flights
        .filter(
          (f) =>
            f.status !== "CANCELLED" &&
            status.simulationTime &&
            Date.parse(f.actualDepartureUtc || f.scheduledDepartureUtc) >
              Date.parse(status.simulationTime),
        )
        .sort(
          (a, b) =>
            Date.parse(a.actualDepartureUtc || a.scheduledDepartureUtc) -
            Date.parse(b.actualDepartureUtc || b.scheduledDepartureUtc),
        ),
    [flights, status.simulationTime],
  );
  const airportOptions = Object.values({
    ...airports,
    ...controlAirports,
  }).sort((a, b) => (a.city || a.name).localeCompare(b.city || b.name));
  const airportSelect = (value: string, change: (v: string) => void) => (
    <select value={value} onChange={(e) => change(e.target.value)} required>
      {airportOptions.map((a) => (
        <option key={a.icaoCode} value={a.icaoCode}>
          {a.icaoCode} · {a.city || a.name}
          {a.country ? ` · ${a.country}` : ""}
        </option>
      ))}
    </select>
  );
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting || !status.online) return;
    setSubmitting(true);
    setError(null);
    try {
      const payload =
        mode === "flight"
          ? {
              origin,
              destination,
              airline,
              flightNumber: number,
              departureInMinutes: departure,
            }
          : kind === "airport_weather"
            ? { airport, weather, delayMinutes: delay, windowMinutes }
            : {
                flightId,
                ...(kind === "delay_flight" ? { delayMinutes: delay } : {}),
              };
      await request("/commands", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          kind: mode === "flight" ? "add_flight" : kind,
          payload,
        }),
      });
      setCommands(await request<Command[]>("/commands"));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to submit request");
    } finally {
      setSubmitting(false);
    }
  };
  const simTime = status.simulationTime
    ? new Date(status.simulationTime).toLocaleString("en-GB", {
        timeZone: "UTC",
        dateStyle: "medium",
        timeStyle: "short",
      }) + " UTC"
    : "—";
  return (
    <section className="control-page" aria-label="Simulation control panel">
      <header className="control-heading">
        <div>
          <p className="eyebrow">SCENARIO LAB</p>
          <h1>Simulation controls</h1>
          <p className="subtitle">
            Create flights and apply operational events at a simulation tick.
          </p>
        </div>
        <button className="secondary-button" onClick={onClose}>
          Close
        </button>
      </header>
      <div
        className={`control-worker ${status.online ? "is-online" : ""}`}
        role="status"
      >
        <strong>
          {status.online
            ? "● Control worker online"
            : "● Control worker offline"}
        </strong>
        <span>Simulation time: {simTime}</span>
        <small>
          {status.online
            ? "Requests are applied when the worker reaches its next tick."
            : "Start a control-enabled simulation to send requests. Existing flight tracking continues independently."}
        </small>
      </div>
      {error && (
        <p className="quality-note" role="alert">
          {error}
        </p>
      )}
      <p className="note">
        Commands affect the current run. Restarting the worker starts a new run;
        previous commands remain in the audit but are not automatically
        replayed.
      </p>
      <TrafficRangeCard
        status={{ ...status, airborne }}
        send={async (payload) => {
          try {
            await request("/commands", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ kind: "set_traffic_range", payload }),
            });
            setCommands(await request<Command[]>("/commands"));
            setError(null);
          } catch (e) {
            setError(e instanceof Error ? e.message : "Unable to set traffic range");
          }
        }}
      />
      <div className="control-layout">
        <section className="control-card">
          <div className="control-tabs">
            <button
              aria-pressed={mode === "flight"}
              onClick={() => setMode("flight")}
            >
              Add flight
            </button>
            <button
              aria-pressed={mode === "event"}
              onClick={() => setMode("event")}
            >
              Trigger event
            </button>
          </div>
          <form onSubmit={submit} className="control-form">
            {mode === "flight" ? (
              <>
                <label>Origin{airportSelect(origin, setOrigin)}</label>
                <label>
                  Destination{airportSelect(destination, setDestination)}
                </label>
                <label>
                  Airline
                  <select
                    value={airline}
                    onChange={(e) => setAirline(e.target.value)}
                  >
                    <option value="AI">Air India</option>
                    <option value="6E">IndiGo</option>
                    <option value="UK">Vistara</option>
                    <option value="IX">Air India Express</option>
                    <option value="SG">SpiceJet</option>
                  </select>
                </label>
                <label>
                  Flight number
                  <input
                    value={number}
                    onChange={(e) => setNumber(e.target.value.toUpperCase())}
                    maxLength={20}
                    pattern="[A-Za-z0-9]+"
                    required
                  />
                </label>
                <label>
                  Departure in simulated minutes
                  <input
                    type="number"
                    min={1}
                    max={720}
                    value={departure}
                    onChange={(e) => setDeparture(Number(e.target.value))}
                    required
                  />
                </label>
                <p className="note">
                  A new V5 seed is created using the selected airports.
                  Long-distance routes are experimental and not validated
                  against real flights.
                </p>
              </>
            ) : (
              <>
                <label>
                  Event type
                  <select
                    value={kind}
                    onChange={(e) => setKind(e.target.value as typeof kind)}
                  >
                    <option value="delay_flight">Delay a flight</option>
                    <option value="cancel_flight">Cancel a flight</option>
                    <option value="airport_weather">Airport weather</option>
                  </select>
                </label>
                {kind === "airport_weather" ? (
                  <>
                    <label>Airport{airportSelect(airport, setAirport)}</label>
                    <label>
                      Weather
                      <select
                        value={weather}
                        onChange={(e) => setWeather(e.target.value)}
                      >
                        <option value="FOG">Fog</option>
                        <option value="THUNDERSTORM">Thunderstorm</option>
                        <option value="HEAVY_RAIN">Heavy rain</option>
                        <option value="HIGH_WIND">High wind</option>
                      </select>
                    </label>
                    <label>
                      Look ahead in simulated minutes
                      <input
                        type="number"
                        min={10}
                        max={360}
                        value={windowMinutes}
                        onChange={(e) =>
                          setWindowMinutes(Number(e.target.value))
                        }
                      />
                    </label>
                    <p className="note">
                      Applies a fixed departure delay to flights from this
                      airport in the chosen window. It does not change airborne
                      trajectories.
                    </p>
                  </>
                ) : (
                  <label>
                    Flight ID
                    <input
                      list="control-flights"
                      value={flightId}
                      onChange={(e) => setFlightId(e.target.value)}
                      placeholder="Choose or enter a flight ID"
                      required
                    />
                    <datalist id="control-flights">
                      {candidates.map((f) => (
                        <option key={f.flightId} value={f.flightId}>
                          {f.flightNumber} · {f.originAirportIcao} →{" "}
                          {f.destinationAirportIcao}
                        </option>
                      ))}
                    </datalist>
                  </label>
                )}
                {kind !== "cancel_flight" && (
                  <label>
                    Delay in simulated minutes
                    <input
                      type="number"
                      min={1}
                      max={240}
                      value={delay}
                      onChange={(e) => setDelay(Number(e.target.value))}
                      required
                    />
                  </label>
                )}
                <p className="note">
                  Delay and cancellation only apply before departure; airborne
                  flights cannot be changed by these controls.
                </p>
              </>
            )}
            <button
              className="control-submit"
              type="submit"
              disabled={!status.online || submitting}
            >
              {submitting
                ? "Sending…"
                : mode === "flight"
                  ? "Add flight"
                  : "Apply event"}
            </button>
          </form>
        </section>
        <details className="control-side"><summary>Request status &amp; weekly events</summary>
          <section className="control-card">
            <h2>Recent requests</h2>
            <p className="note">
              Queued requests wait for the worker. Applied means the running
              simulation accepted the change.
            </p>
            <div className="control-list">
              {commands.length ? (
                commands.map((c) => {
                  const added=c.kind==='add_flight' ? parseAddedFlight(c.message) : null;
                  const airportName=(code:string)=>{const a=controlAirports[code]||airports[code];return (a?.city||a?.name||code)+' ('+code+')'};
                  return <article key={c.id}>
                    <div>
                      <strong>{added ? added.number : c.kind.replaceAll("_", " ")}</strong>
                      <span
                        className={`command-status command-status--${c.status.toLowerCase()}`}
                      >
                        {c.status}
                      </span>
                    </div>
                    {added ? <div className="request-details">
                      <p><strong>{airportName(added.origin)} → {airportName(added.destination)}</strong></p>
                      <p>Departs <strong>{new Date(added.departure).toLocaleString('en-GB',{timeZone:'UTC',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'})} UTC</strong> (simulation time)</p>
                      {added.wait!==null && <p>{added.wait>0 ? 'Route wait: '+readableWait(added.wait)+' — an earlier flight on this route must finish first.' : 'No route wait.'}</p>}
                    </div> : <p>{c.message || 'Waiting for the simulation worker.'}</p>}
                    <small>
                      Submitted {new Date(c.createdAt).toLocaleString()} (your time) ·{" "}
                      {c.id.slice(0, 8)}
                    </small>
                  </article>;
                })
              ) : (
                <p className="note">No control requests yet.</p>
              )}
            </div>
          </section>
          <section className="control-card">
            <h2>Generated weekly events</h2>
            <p className="note">
              Generated when the simulation starts. Week 1 is the baseline;
              later weeks contain randomized events.
            </p>
            <div className="control-list">
              {weekly.length ? (
                weekly.map((e, i) => (
                  <article key={i}>
                    <strong>{(e.type || "EVENT").replaceAll("_", " ")}</strong>
                    <p>
                      {[
                        e.name,
                        e.airport,
                        e.flight_id,
                        e.day ? `day ${e.day}` : null,
                        e.severity != null ? `severity ${e.severity}` : null,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                  </article>
                ))
              ) : (
                <p className="note">No weekly events recorded for this run.</p>
              )}
            </div>
            {weeklyTotalPages > 1 && (
              <nav className="table-pagination" aria-label="Weekly event pages">
                <button
                  type="button"
                  disabled={weeklyPage <= 1}
                  onClick={() => setWeeklyPage((p) => p - 1)}
                >
                  Previous
                </button>
                <span>
                  {weeklyPage} / {weeklyTotalPages}
                </span>
                <button
                  type="button"
                  disabled={weeklyPage >= weeklyTotalPages}
                  onClick={() => setWeeklyPage((p) => p + 1)}
                >
                  Next
                </button>
              </nav>
            )}
          </section>
        </details>
      </div>
    </section>
  );
}
