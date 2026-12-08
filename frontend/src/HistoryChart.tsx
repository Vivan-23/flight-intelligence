import type { CoveredPoint } from "./api";
export function HistoryChart({
  points,
  field,
  title,
  unit,
}: {
  points: CoveredPoint[];
  field: "altitudeFt" | "groundSpeedKt" | "verticalRateFpm";
  title: string;
  unit: string;
}) {
  const valid = points.flatMap((p) =>
    typeof p[field] === "number" &&
    Number.isFinite(p[field]) &&
    Number.isFinite(Date.parse(p.timestampUtc))
      ? [{ t: Date.parse(p.timestampUtc), v: p[field] as number }]
      : [],
  );
  if (!valid.length)
    return (
      <section className="history-chart">
        <h3>{title}</h3>
        <p className="note">No recorded measurements yet.</p>
      </section>
    );
  const low = Math.min(...valid.map((p) => p.v)),
    high = Math.max(...valid.map((p) => p.v));
  const start = valid[0].t,
    end = valid[valid.length - 1].t;
  const path = valid
    .map(
      (p, i) =>
        `${i ? "L" : "M"}${40 + ((p.t - start) / Math.max(1, end - start)) * 500},${135 - ((p.v - low) / Math.max(1, high - low)) * 110}`,
    )
    .join(" ");
  const time = (n: number) =>
    new Date(n).toLocaleTimeString("en-GB", {
      timeZone: "UTC",
      hour: "2-digit",
      minute: "2-digit",
    });
  return (
    <section className="history-chart">
      <h3>
        {title}
        <span>
          {Math.round(valid[valid.length - 1].v).toLocaleString()} {unit}
        </span>
      </h3>
      <svg
        viewBox="0 0 580 175"
        role="img"
        aria-label={`${title}: ${Math.round(low)} to ${Math.round(high)} ${unit}, ${time(start)} to ${time(end)} UTC`}
      >
        <path
          d="M40 25H540 M40 80H540 M40 135H540"
          stroke="#294256"
          fill="none"
        />
        <path d={path} fill="none" stroke="#75dfcd" strokeWidth="2" />
        <text x="40" y="17">
          {Math.round(high)} {unit}
        </text>
        <text x="40" y="154">
          {Math.round(low)}
        </text>
        <text x="40" y="171">
          {time(start)} UTC
        </text>
        <text x="540" y="171" textAnchor="end">
          {time(end)} UTC
        </text>
      </svg>
    </section>
  );
}
