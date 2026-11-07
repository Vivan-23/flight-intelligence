# Flight Intelligence frontend

React + TypeScript + Vite, Tailwind utilities, Leaflet/OpenStreetMap and SignalR.

## Run

Start the API at http://localhost:8080, then run `npm install` and `npm run dev` in this directory. Set `VITE_API_BASE_URL` in `.env.local` for another API host.

- `/`: operations dashboard with airline/origin/destination/model-phase/status filters and a sortable, paginated flight board.
- `/#map`: full-window map with collapsible flight sidebar, airport schedules, map-only mode and recorded trails.
- `/flights/:flightId`: REST-loaded flight details, telemetry charts and a flight-specific SignalR subscription.

Production hosts must serve `index.html` for frontend routes, including `/flights/*`. The API is hosted separately; configure its CORS origin for deployment.

## Architecture

- `hooks/useFlightData.ts`: snapshots, connections, batched updates, retries and reconnect recovery; optionally scoped to one flight.
- `domain.ts`: pure coordinate validation, event ordering, status derivation and filtering.
- `api.ts`: typed REST access, request timeout and bounded pagination.
- `realtime.ts`: dashboard/flight subscriptions and reconnect management.
- `FlightMap.tsx`, `AircraftMarker.tsx`: selection, persisted trails and 350ms interpolation between received observations only; reduced-motion supported.
- `FlightDetailPage.tsx`, `HistoryChart.tsx`: per-flight view and recorded telemetry charts.
- `FlightFilters.tsx`, `FlightTable.tsx`, `FlightCard.tsx`, `AirportSchedule.tsx`: presentation components.
- `formatters.ts`: shared formatting.

## Checks

`npm test`: ordering, validation, filters, truthful status, subscription scope, recovery and cleanup tests.
`npm run build`: type-check and production build.
`npm run format:check`: formatting check. `npm run format`: apply formatting.

## Phase 1–5 delivery and limits

Foundation, dashboard, flight details/history charts, resilience and responsive styling are implemented. Aircraft without recorded positions stay in the flight board, not at invented map locations. Motion colors use vertical rate; unreliable model phases remain visible separately. Schedule expiry is labelled Arrival time passed, not confirmed landing. Missing aircraft registration is Not assigned.

The additive covered-path API response includes altitude, ground speed and vertical rate. Rebuild the API to use it.

The simulator emits one next-state observation, not a 60-second forecast horizon. That part of Phase 3 is unavailable and explicitly labelled in the UI; no future route is invented. Playback and analytics remain deferred. Historical model phase/altitude conflicts and synthetic adjusted arrival times remain model limitations.

Visual browser QA remains outstanding because local browser control is disabled. Responsive layouts, focus styles, labelled forms and reduced-motion support are implemented.

Tailwind setup follows https://tailwindcss.com/docs/installation/using-vite. Theme/utilities are imported without Preflight to preserve Leaflet styles.
