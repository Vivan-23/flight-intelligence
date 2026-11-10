import { formatRemainingTime } from "./formatters";
export function JourneyProgress({
  departure,
  arrival,
  now,
  flightNumber,
}: {
  departure: number;
  arrival: number;
  now: number;
  flightNumber: string;
}) {
  const valid =
    [departure, arrival, now].every(Number.isFinite) && arrival > departure;
  const progress = valid
    ? Math.max(
        0,
        Math.min(100, ((now - departure) / (arrival - departure)) * 100),
      )
    : 0;
  return (
    <div className="inspector-journey">
      <div
        className="journey"
        role="progressbar"
        aria-label={"Estimated time progress for " + flightNumber}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(progress)}
      >
        <div className="journey__fill" style={{ width: progress + "%" }} />
        <span
          className="journey__plane"
          style={{ left: progress + "%" }}
          aria-hidden="true"
        >
          ✈
        </span>
      </div>
      <div className="journey-labels">
        <span>
          {valid
            ? Math.round(progress) + "% of planned time"
            : "Schedule unavailable"}
        </span>
        <span>
          {!valid
            ? "—"
            : now < departure
              ? "Departs in " + formatRemainingTime((departure - now) / 60000)
              : now >= arrival
                ? "Delayed " + formatRemainingTime((now - arrival) / 60000)
                : formatRemainingTime((arrival - now) / 60000) + " remaining"}
        </span>
      </div>
    </div>
  );
}
