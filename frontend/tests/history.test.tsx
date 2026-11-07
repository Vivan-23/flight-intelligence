import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { HistoricalPage } from "../src/HistoricalPage";
const mocks = vi.hoisted(() => ({ range: vi.fn(), snapshot: vi.fn() }));
vi.mock("../src/api", () => ({ api: { historyRange: mocks.range, historySnapshot: mocks.snapshot } }));
vi.mock("../src/FlightMap", () => ({ default: ({ flights, historicalAt }: any) => <div data-testid="history-map">{flights.length} flights at {historicalAt}</div> }));
afterEach(() => { cleanup(); vi.resetAllMocks(); });
const flight = { flightId:"F1", flightNumber:"AI101", airlineName:"Air India", originAirportIcao:"VIDP", destinationAirportIcao:"VABB", scheduledDepartureUtc:"2026-11-16T00:00:00Z", scheduledArrivalUtc:"2026-11-16T02:00:00Z", status:"SCHEDULED", delayMinutes:0, isExtraFlight:false, isRerouted:false };
it("loads the first recorded snapshot and shows an empty gap when a user selects a different time", async () => {
 mocks.range.mockResolvedValue({first:"2026-11-16T00:00:00Z",last:"2026-11-16T02:00:00Z"});
 mocks.snapshot.mockImplementation(async (time: string) => ({ flights: time.includes("00:00:00") ? [{ flightId:"F1", timestampUtc:time, latitude:20, longitude:77 }] : [] }));
 render(<HistoricalPage flights={[flight]} airports={{}} loading={false} error={null} />);
 await waitFor(() => expect(screen.getByTestId("history-map").textContent).toContain("1 flights"));
 fireEvent.change(screen.getByLabelText("Choose date and time (UTC)"), { target:{value:"2026-11-16T01:00"} });
 await waitFor(() => expect(screen.getByText("No flight positions recorded at this time.")).toBeTruthy());
 expect(screen.getByTestId("history-map").textContent).toContain("0 flights");
 expect(mocks.snapshot).toHaveBeenLastCalledWith("2026-11-16T01:00:00.000Z");
});
it("shows a useful error when the history range cannot be loaded", async () => {
 mocks.range.mockRejectedValue(new Error("offline"));
 render(<HistoricalPage flights={[]} airports={{}} loading={false} error={null} />);
 expect(await screen.findByRole("alert")).toBeTruthy();
});
