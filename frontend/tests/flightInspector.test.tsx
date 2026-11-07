import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { FlightInspector } from "../src/FlightInspector";
import type { FlightView } from "../src/types";
afterEach(cleanup);
it("shows measured motion and explains that terminal is a distance-based guidance region", () => {
 const flight = {flightId:"F1",flightNumber:"AI1",airlineName:"Air India",originAirportIcao:"VIDP",destinationAirportIcao:"VABB",scheduledDepartureUtc:"2026-11-30T05:00:00Z",scheduledArrivalUtc:"2026-11-30T08:00:00Z",status:"SCHEDULED",delayMinutes:0,isExtraFlight:false,isRerouted:false,state:{flightId:"F1",timestampUtc:"2026-11-30T06:00:00Z",latitude:20,longitude:77,altitudeFt:31000,groundSpeedKt:300,verticalRateFpm:-1200,trackDeg:90,accelerationKtPerSec:0,turnRateDegPerSec:0,phase:"TERMINAL"}} as FlightView;
 render(<FlightInspector flight={flight} airports={{}} points={1} />);
 expect(screen.getByText("Descending")).toBeTruthy();
 expect(screen.getByText(/Model guidance region: terminal/)).toBeTruthy();
 expect(screen.queryByText(/conflicts with the reported altitude/)).toBeNull();
});
