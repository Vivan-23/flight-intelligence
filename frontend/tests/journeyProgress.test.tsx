import { render, screen, cleanup } from "@testing-library/react";
import { afterEach, describe, it, expect } from "vitest";
import { JourneyProgress } from "../src/JourneyProgress";
afterEach(cleanup);
describe("selected flight journey", () => {
  it("shows progress and remaining time from simulation timestamps", () => {
    render(
      <JourneyProgress
        flightNumber="AI1"
        departure={0}
        arrival={3600000}
        now={900000}
      />,
    );
    expect(screen.getByRole("progressbar").getAttribute("aria-valuenow")).toBe(
      "25",
    );
    expect(screen.getByText("25% of planned time")).toBeTruthy();
    expect(screen.getByText(/0h 45m.*remaining/)).toBeTruthy();
  });
  it("does not claim landing from a passed arrival estimate", () => {
    render(
      <JourneyProgress
        flightNumber="AI1"
        departure={0}
        arrival={3600000}
        now={4000000}
      />,
    );
    // Past the planned arrival the aircraft is reported as late, never landed.
    expect(screen.getByText(/^Delayed 0h 7m/)).toBeTruthy();
    expect(screen.queryByText(/arrived|landed/i)).toBeNull();
    expect(screen.getByRole("progressbar").getAttribute("aria-valuenow")).toBe(
      "100",
    );
  });
  it("handles invalid schedule data", () => {
    render(
      <JourneyProgress
        flightNumber="AI1"
        departure={NaN}
        arrival={0}
        now={100}
      />,
    );
    expect(screen.getByText("Schedule unavailable")).toBeTruthy();
  });
});
