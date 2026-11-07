import {
  HubConnectionBuilder,
  HubConnectionState,
  LogLevel,
  type HubConnection,
} from "@microsoft/signalr";
import { API_BASE_URL } from "./api";
import type { FlightState } from "./types";

export type RealtimeStatus =
  "connecting" | "connected" | "reconnecting" | "offline";
export function createFlightStateConnection(options: {
  flightId?: string;
  onState: (state: FlightState) => void;
  onStatus: (status: RealtimeStatus) => void;
  onReconnect: () => void;
}): HubConnection {
  const connection = new HubConnectionBuilder()
    .withUrl(`${API_BASE_URL}/hubs/flight-states`)
    .withAutomaticReconnect([0, 2_000, 5_000, 10_000])
    .configureLogging(
      import.meta.env.DEV ? LogLevel.Information : LogLevel.Warning,
    )
    .build();
  connection.on("flightStateUpdated", options.onState);
  connection.onreconnecting(() => options.onStatus("reconnecting"));
  connection.onreconnected(async () => {
    try {
      await subscribe(connection, options.flightId);
      options.onStatus("connected");
      options.onReconnect();
    } catch {
      options.onStatus("offline");
      await connection.stop();
    }
  });
  connection.onclose(() => options.onStatus("offline"));
  return connection;
}
export async function startDashboardConnection(
  connection: HubConnection,
  onStatus: (status: RealtimeStatus) => void,
  flightId?: string,
) {
  if (connection.state !== HubConnectionState.Disconnected) return;
  onStatus("connecting");
  try {
    await connection.start();
    await subscribe(connection, flightId);
    onStatus("connected");
  } catch (error) {
    // A connected transport without its subscription must not appear live.
    await connection.stop();
    throw error;
  }
}

async function subscribe(connection: HubConnection, flightId?: string) {
  if (flightId) await connection.invoke("SubscribeToFlight", flightId);
  else await connection.invoke("SubscribeToDashboard");
}
