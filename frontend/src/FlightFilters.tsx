import type { Airport, FlightView } from "./types";
import {
  airportCountryGroup,
  emptyFilters,
  type AirportGroup,
  type Filters,
} from "./domain";
import { Search01Icon, FilterResetIcon } from "hugeicons-react";

const REGION_GROUPS: [AirportGroup, string][] = [
  ["domestic", "Domestic"],
  ["north", "North"],
  ["south", "South"],
  ["east", "East"],
  ["west", "West"],
  ["international", "International"],
];

function AirportGroupFilter({
  legend,
  groups,
  chosen,
  airports,
  onChange,
}: {
  legend: string;
  groups: AirportGroup[];
  chosen: string[];
  airports: Record<string, Airport>;
  onChange: (groups: AirportGroup[], chosen: string[]) => void;
}) {
  const toggleGroup = (group: AirportGroup) => {
    if (groups.includes(group)) {
      // Dropping a country group also drops its individually chosen airports.
      onChange(
        groups.filter((g) => g !== group),
        chosen.filter((code) => airportCountryGroup(airports[code]) !== group),
      );
    } else {
      onChange([...groups, group], chosen);
    }
  };
  const toggleAirport = (code: string) =>
    onChange(
      groups,
      chosen.includes(code)
        ? chosen.filter((c) => c !== code)
        : [...chosen, code],
    );
  const countryList = (group: "domestic" | "international", title: string) => {
    const codes = Object.keys(airports)
      .filter((code) => airportCountryGroup(airports[code]) === group)
      .sort();
    const selected = chosen.filter((code) => codes.includes(code)).length;
    return (
      <details className="airport-group-list">
        <summary>
          {title} airports ({selected ? `${selected} selected` : "all"})
        </summary>
        {codes.map((code) => (
          <label key={code}>
            <input
              type="checkbox"
              checked={chosen.includes(code)}
              onChange={() => toggleAirport(code)}
            />
            {`${code} · ${airports[code].city || airports[code].name}`}
          </label>
        ))}
      </details>
    );
  };
  return (
    <fieldset className="airport-group-filter">
      <legend>{legend}</legend>
      {REGION_GROUPS.map(([group, label]) => (
        <label key={group}>
          <input
            type="checkbox"
            checked={groups.includes(group)}
            onChange={() => toggleGroup(group)}
          />
          {label}
        </label>
      ))}
      {groups.includes("domestic") && countryList("domestic", "Domestic")}
      {groups.includes("international") &&
        countryList("international", "International")}
    </fieldset>
  );
}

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
  const select = (
    key: "airline" | "origin" | "destination" | "phase" | "status",
    label: string,
    values: string[],
  ) => (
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
      {select("origin", "Origin airport", options("originAirportIcao"))}
      {select(
        "destination",
        "Destination airport",
        options("destinationAirportIcao"),
      )}
      <AirportGroupFilter
        legend="Origin"
        groups={value.originGroups}
        chosen={value.originAirports}
        airports={airports}
        onChange={(originGroups, originAirports) =>
          onChange({ ...value, originGroups, originAirports })
        }
      />
      <AirportGroupFilter
        legend="Destination"
        groups={value.destinationGroups}
        chosen={value.destinationAirports}
        airports={airports}
        onChange={(destinationGroups, destinationAirports) =>
          onChange({ ...value, destinationGroups, destinationAirports })
        }
      />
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
