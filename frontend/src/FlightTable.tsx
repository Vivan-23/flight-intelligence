import { useState } from "react";
import type { FlightView } from "./types";
import { flightStatus, motion } from "./domain";
import { formatNumber } from "./formatters";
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
    <section className="flight-table-section">
      <div className="section-heading">
        <h2>
          Flight board <small>{flights.length}</small>
        </h2>
        <label>
          Sort{" "}
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value as typeof sort)}
          >
            <option value="flightNumber">Flight number</option>
            <option value="altitude">Highest altitude</option>
            <option value="speed">Fastest first</option>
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
                    className="text-button"
                    onClick={() => onSelect(f.flightId)}
                  >
                    {f.flightNumber}
                  </button>
                  <small>{f.airlineName}</small>
                </td>
                <td>
                  {f.originAirportIcao} → {f.destinationAirportIcao}
                </td>
                <td>
                  <span className="status-chip">{flightStatus(f, now)}</span>
                </td>
                <td>
                  {motion(f)}
                  <small>{f.state?.phase || "—"}</small>
                </td>
                <td>{formatNumber(f.state?.altitudeFt, "ft")}</td>
                <td>{formatNumber(f.state?.groundSpeedKt, "kt")}</td>
                <td>
                  <a href={`/flights/${encodeURIComponent(f.flightId)}`}>
                    Open ↗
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
