import type { Airport, FlightView } from "./types";
import { emptyFilters, type Filters } from "./domain";
import { Search01Icon, FilterResetIcon } from "hugeicons-react";

export function FlightFilters({
  value,
  onChange,
  flights,
  airports,
}: {
  value: Filters;
  onChange: (v: Filters) => void;
  flights: FlightView[];
  airports: Record<string, Airport>;
}) {
  const options = (
    key: "airlineName" | "originAirportIcao" | "destinationAirportIcao",
  ) => [...new Set(flights.map((f) => f[key]))].filter(Boolean).sort();
  const select = (key: keyof Filters, label: string, values: string[]) => (
    <label>
      {label}
      <select
        value={value[key]}
        onChange={(e) => onChange({ ...value, [key]: e.target.value })}
      >
        <option value="">All</option>
        {values.map((v) => (
          <option key={v} value={v}>
            {airports[v] ? `${v} · ${airports[v].city || airports[v].name}` : v}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <section className="filter-bar" aria-label="Flight filters">
      <label>
        <span className="flex items-center gap-1.5 text-zinc-300">
          <Search01Icon size={14} className="text-zinc-400" />
          Search
        </span>
        <input
          type="search"
          placeholder="Flight number or ID"
          value={value.search}
          onChange={(e) => onChange({ ...value, search: e.target.value })}
        />
      </label>
      {select("airline", "Airline", options("airlineName"))}
      {select("origin", "Origin", options("originAirportIcao"))}
      {select("destination", "Destination", options("destinationAirportIcao"))}
      {select(
        "phase",
        "Model phase",
        [
          ...new Set(
            flights.flatMap((f) => (f.state?.phase ? [f.state.phase] : [])),
          ),
        ].sort(),
      )}
      {select("status", "Status", [
        "Active",
        "Delayed",
        "Scheduled",
        "No recent position",
        "Arrival time passed",
        "Arrived",
        "Cancelled",
      ])}
      <button
        className="secondary-button flex items-center justify-center gap-1.5"
        onClick={() => onChange({ ...emptyFilters })}
      >
        <FilterResetIcon size={14} />
        Reset filters
      </button>
    </section>
  );
}
