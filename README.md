# Flight Intelligence

Flight Intelligence is a full-stack, simulated air-traffic operations platform. It turns a scheduled flight network into a live operational view: aircraft move across an interactive map, flight and airport details update in real time, and users can introduce controlled disruptions such as delays, cancellations, weather events, and additional flights.

It is designed as a systems project rather than a flight-data product. Every aircraft position, schedule and weather condition is simulated; no real-time flight-tracking feed is used.

## What you can explore

- A live, India-first flight map with domestic and India-connected international routes
- Aircraft telemetry including position, altitude, speed, heading, vertical rate and flight phase
- Flight routes, covered trails, journey progress, delays, and flight-detail views
- Airport panels with schedules and simulated weather information
- Search and filters for airline, route, airport region, status and model phase
- Simulation controls to add a flight, delay or cancel a flight, or apply an airport weather event
- Command status tracking and historical playback of saved flight states

## How it works

```text
V6 schedule + V5 ML flight simulation
                 |
                 v
          Python simulation worker
                 |
                 v
             RabbitMQ events
                 |
                 v
       .NET API + PostgreSQL database
                 |
                 v
      SignalR live updates + REST endpoints
                 |
                 v
       React / TypeScript / Leaflet map UI
```

The Python worker builds a scheduled aviation world and advances it by 10 simulated seconds per simulation tick. It uses the existing V5 realtime trajectory model to generate the next state of each active aircraft. Flight-state messages are published through RabbitMQ; the .NET backend persists them in PostgreSQL and broadcasts updates through SignalR to the frontend.

The map is therefore a view of the same data pipeline used by the backend, not a frontend-only animation.

## Tech stack

| Area | Technology |
| --- | --- |
| Simulation and ML | Python, PyTorch, GRU, HistGradientBoosting, TabPFN |
| Messaging | RabbitMQ |
| Backend | ASP.NET Core, C#, REST, SignalR |
| Data | PostgreSQL |
| Frontend | React, TypeScript, Vite, Leaflet |
| Runtime | Docker Compose, CUDA-enabled worker |

## Quick start

### Prerequisites

- Docker Desktop with Docker Compose
- NVIDIA GPU support and compatible drivers for the simulation worker
- Node.js and npm for the frontend
- A TabPFN token in a local `.env` file

Clone the repository and create your local environment file:

```powershell
git clone https://github.com/Vivan-23/flight-intelligence.git
cd flight-intelligence
Copy-Item .env.example .env
```

Set `TABPFN_TOKEN` in `.env`. Do not commit this file.

### Start with the included saved simulation

The repository includes an ML dataset archive, a PostgreSQL snapshot and a matching simulation checkpoint. This lets a fresh clone start from the saved simulated world rather than an empty database.

```powershell
python scripts/restore_ml_data.py
.\scripts\restore_runtime_snapshot.ps1
docker compose up -d --build

cd frontend
npm ci
npm run dev
```

Open:

- Frontend: `http://localhost:5173`
- API documentation: `http://localhost:8080/swagger/index.html`
- RabbitMQ management: `http://localhost:15672`

The simulation worker loads its models before it begins publishing. Follow its startup progress with:

```powershell
docker compose logs -f simulation
```

### Start with a clean simulation

If you do not want to restore the supplied database and checkpoint, restore the ML data and start the services normally:

```powershell
python scripts/restore_ml_data.py
docker compose up -d --build
```

The API creates its schema and the worker provisions the simulated flight catalogue.

## Simulation behaviour

- The simulation uses a shared world clock with a 10-second simulated step.
- Flights do not disappear merely because their planned arrival time passes: they remain visible and are marked delayed until the trajectory model confirms arrival.
- The worker saves a durable checkpoint to its Docker volume so normal worker restarts can resume the scheduled world.
- Airport weather events are operational scheduling rules; they delay eligible departures rather than directly modifying an aircraft already in flight.
- International routes are intentionally limited to flights connected to India.

## Project structure

```text
FlightIntelligenceBackend/   ASP.NET Core API, SignalR hub and RabbitMQ consumer
frontend/                    React map application and UI tests
notebooks/v6_simulation/     V6 scheduling world, V5 adapter and simulation worker
models/                      Trained model checkpoint and normalization artifacts
data/ml-dataset/             Checksummed split archive of required ML data
database/                    PostgreSQL snapshot used for recovery
runtime-snapshot/            Saved V6 simulation checkpoint
scripts/                     Dataset and runtime restoration tools
```

## Validation

```powershell
# Frontend
cd frontend
npm test
npm run build

# .NET backend
dotnet build FlightIntelligenceBackend/FlightIntelligenceBackend/FlightIntelligenceBackend.csproj

# Simulation tests (inside an environment with worker dependencies)
python -m unittest discover -s notebooks/v6_simulation/tests
```

## Notes for reviewers

- This is a local-development project. The control API is intentionally unauthenticated and service ports are bound to localhost; authentication and deployment hardening are required before any public deployment.
- The system is built to demonstrate an end-to-end ML, messaging, backend, database and realtime frontend pipeline. It is not a production flight-tracking service.
- The included database and checkpoint are simulation artifacts. They contain no API keys; credentials remain local in `.env`.

## Versioning

`v1` is the preserved baseline. Ongoing work continues on `main`; a future stable milestone can be published as `v2`.
