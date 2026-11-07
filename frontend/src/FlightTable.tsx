import { useState } from "react";
import type { FlightView } from "./types";
import { flightStatus, motion } from "./domain";
import { formatNumber } from "./formatters";
import { Airplane01Icon, ArrowRight01Icon, Sorting05Icon, LinkSquare02Icon } from "hugeicons-react";

export function FlightTable({
  flights,
  now,
  selectedId,
  onSelect,
}: {
  flights: FlightView[];
  now: number;
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const [sort, setSort] = useState<"flightNumber" | "altitude" | "speed">(
    "flightNumber",
  );
  const [page, setPage] = useState(0);
  const ordered = [...flights].sort((a, b) =>
    sort === "flightNumber"
      ? a.flightNumber.localeCompare(b.flightNumber)
      : sort === "altitude"
        ? (b.state?.altitudeFt || 0) - (a.state?.altitudeFt || 0)
        : (b.state?.groundSpeedKt || 0) - (a.state?.groundSpeedKt || 0),
  );
  const last = Math.max(0, Math.ceil(ordered.length / 50) - 1),
    current = Math.min(page, last);
  return (
    <section className="flight-table-section rounded-xl bg-zinc-950/80 border border-zinc-800/80 shadow-md">
      <div className="section-heading mb-4 flex items-center justify-between">
        <h2 className="text-lg font-semibold tracking-tight text-white flex items-center gap-2">
          <Airplane01Icon size={18} className="text-zinc-400" />
          Flight board <small className="text-xs px-2 py-0.5 rounded-full bg-zinc-900 border border-zinc-800 text-zinc-300 font-mono font-medium">{flights.length}</small>
        </h2>
        <label className="flex items-center gap-2 text-xs text-zinc-400 bg-zinc-900 border border-zinc-800 px-3 py-1.5 rounded-lg shadow-sm">
          <Sorting05Icon size={14} className="text-zinc-400" />
          <span>Sort</span>
          <select
            className="bg-transparent text-white border-0 text-xs focus:ring-0 cursor-pointer"
            value={sort}
            onChange={(e) => setSort(e.target.value as typeof sort)}
          >
            <option value="flightNumber" className="bg-zinc-900 text-white">Flight number</option>
            <option value="altitude" className="bg-zinc-900 text-white">Highest altitude</option>
            <option value="speed" className="bg-zinc-900 text-white">Fastest first</option>
          </select>
        </label>
      </div>
      <div className="table-scroll">
        <table>
          <caption className="sr-only">
            Filtered flights and latest observations
          </caption>
          <thead>
            <tr>
              <th>Flight</th>
              <th>Route</th>
              <th>Status</th>
              <th>Motion / model phase</th>
              <th>Altitude</th>
              <th>Speed</th>
              <th>Details</th>
            </tr>
          </thead>
          <tbody>
            {ordered.slice(current * 50, current * 50 + 50).map((f) => (
              <tr
                key={f.flightId}
                className={selectedId === f.flightId ? "selected-row" : ""}
                onClick={() => onSelect(f.flightId)}
              >
                <td>
                  <button
                    className="text-button font-mono font-semibold"
                    onClick={() => onSelect(f.flightId)}
                  >
                    {f.flightNumber}
                  </button>
                  <small>{f.airlineName}</small>
                </td>
                <td>
                  <span className="font-mono flex items-center gap-1.5">
                    {f.originAirportIcao}
                    <ArrowRight01Icon size={12} className="text-zinc-500" />
                    {f.destinationAirportIcao}
                  </span>
                </td>
                <td>
                  <span className="status-chip">{flightStatus(f, now)}</span>
                </td>
                <td>
                  {motion(f)}
                  <small>{f.state?.phase || "—"}</small>
                </td>
                <td className="font-mono">{formatNumber(f.state?.altitudeFt, "ft")}</td>
                <td className="font-mono">{formatNumber(f.state?.groundSpeedKt, "kt")}</td>
                <td>
                  <a
                    className="inline-flex items-center gap-1 text-zinc-300 hover:text-white transition-colors text-xs font-medium"
                    href={`/flights/${encodeURIComponent(f.flightId)}`}
                  >
                    Open
                    <LinkSquare02Icon size={12} className="text-zinc-400" />
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!flights.length && (
        <p className="empty">No flights match these filters.</p>
      )}
      {last > 0 && (
        <nav className="table-pagination" aria-label="Flight table pages">
          <button disabled={current === 0} onClick={() => setPage(current - 1)}>
            Previous
          </button>
          <span>
            {current + 1} / {last + 1}
          </span>
          <button
            disabled={current === last}
            onClick={() => setPage(current + 1)}
          >
            Next
          </button>
        </nav>
      )}
    </section>
  );
}
