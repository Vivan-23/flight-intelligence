import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AirportSchedule } from "../src/AirportSchedule";

const mocks = vi.hoisted(() => ({ timetable: vi.fn() }));
vi.mock("../src/api", () => ({
  API_BASE_URL: "",
  airportTimetable: mocks.timetable,
  cachedAirportTimetable: () => undefined,
}));

afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.clearAllMocks(); });

describe("airport timetable", () => {
  it("survives an extension wrapping timetable text before the response arrives", async () => {
    const airport = { icaoCode: "EIDW", name: "Dublin", latitude: 53.42, longitude: -6.27 };
    let finish!: (value: { departures: never[]; arrivals: never[] }) => void;
    mocks.timetable.mockReturnValue(new Promise(resolve => { finish = resolve; }));
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => ({ events: [], controls: [] }) }));
    render(<AirportSchedule airport={airport} airports={{ EIDW: airport }} flights={[]} runPrefix="rtest" simulationTime={Date.parse("2026-12-09T12:00:00Z")} onClose={() => {}} />);
    const note = screen.getByText(/Times are scheduled/);
    const wrapper = document.createElement("span");
    wrapper.textContent = note.textContent;
    note.replaceChildren(wrapper);
    finish({ departures: [], arrivals: [] });
    expect(await screen.findByText("No departures scheduled for this date.")).toBeTruthy();
    expect(screen.getByLabelText("Dublin schedule")).toBeTruthy();
  });
  it("loads departures and arrivals independently of live map flights", async () => {
    const dublin = { icaoCode: "EIDW", name: "Dublin", latitude: 53.42, longitude: -6.27 };
    const outbound = { flightId: "rtest-1", flightNumber: "AI123", airlineName: "Air India", originAirportIcao: "EIDW", destinationAirportIcao: "VIDP", scheduledDepartureUtc: "2026-12-09T19:20:00Z", scheduledArrivalUtc: "2026-12-10T04:20:00Z", status: "SCHEDULED", delayMinutes: 0, isExtraFlight: false, isRerouted: false };
    const inbound = { ...outbound, flightId: "rtest-2", flightNumber: "AI456", originAirportIcao: "VIDP", destinationAirportIcao: "EIDW", scheduledArrivalUtc: "2026-12-09T08:00:00Z" };
    mocks.timetable.mockResolvedValue({ departures: [outbound], arrivals: [inbound] });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => ({ events: [], controls: [] }) }));
    render(<AirportSchedule airport={dublin} airports={{ EIDW: dublin }} flights={[]} runPrefix="rtest" simulationTime={Date.parse("2026-12-09T12:00:00Z")} onClose={() => {}} />);
    expect(await screen.findByText("AI123")).toBeTruthy();
    expect(mocks.timetable).toHaveBeenCalledWith("EIDW", "2026-12-09", "rtest", true);
    fireEvent.click(screen.getByRole("button", { name: "Arrivals" }));
    expect(screen.getByText("AI456")).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/Schedule date/), { target: { value: "2026-12-10" } });
    await waitFor(() => expect(mocks.timetable).toHaveBeenCalledWith("EIDW", "2026-12-10", "rtest", true));
  });
});
