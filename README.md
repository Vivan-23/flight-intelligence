# Flight Intelligence

A simulated India-centred air traffic system. A Python worker generates aircraft trajectories with a GRU and a gradient-boosting model, a .NET API stores them in PostgreSQL, and a React map shows the traffic live. All schedules, disruptions and positions are synthetic.

## Model

Each aircraft is advanced every 10 simulated seconds (the clock runs at 10x real time).

- **GRU** (PyTorch, 2 layers, 256 hidden units) reads the last 30 states of a flight and predicts its next state. Inputs are latitude, longitude, altitude, ground speed, vertical rate, acceleration, turn rate and track (as sine and cosine). The live 10 s history is resampled to the 20 s spacing the GRU was trained on.
- **HistGradientBoosting** (scikit-learn, one model per control) predicts the next vertical rate, acceleration and turn rate from the current state plus distance and bearing to the destination.
- The two are blended (GRU 60%, HGB 40%) into a proposed vertical rate, acceleration and turn rate.

The models do not fly the aircraft directly. A guidance layer computes a nominal control from the destination, a cruise and descent profile, a 3-degree glide path and a speed plan. The learned controls may shift that nominal control by a bounded amount, which shrinks to zero near the airport. Controls are smoothed and rate-limited, then speed, altitude, heading and position are integrated with physical limits. This keeps every flight smooth and guarantees it reaches its destination.

Inference is batched: one GPU call for the GRU and one HGB call per control cover all airborne aircraft each tick.

Training data is synthetic (`data/gold/synthetic/`), so the models reproduce generated behaviour, not real flights.

## Simulation

- 75 airports (45 Indian, 30 international) and 231 directed routes. Every international route has an Indian endpoint.
- A weekly schedule with delays, cancellations, weather and operational events.
- Capacity rules: 10 minutes between departures on the same route, and at most 200 planned airborne flights (extra demand waits on the ground).
- Live controls: add, delay or cancel flights, apply airport weather, or set a target range of airborne aircraft.
- Checkpoints every 60 ticks; the worker resumes from the last checkpoint after a restart.

## RabbitMQ and SignalR

- **RabbitMQ** carries flight states from the worker to the API. Each tick is published in one transaction. The API consumes in batches of up to 500 and writes them to PostgreSQL in one transaction, deduplicating by event ID. Invalid messages go to a dead-letter queue. A second, per-run queue carries control commands from the API to the worker.
- **SignalR** pushes each newly stored state from the API to the browser, so the map updates without polling.

## Stack

| Part | Technology |
|---|---|
| Worker | Python 3.12, PyTorch (CUDA), scikit-learn, pandas, pika |
| Backend | ASP.NET Core (.NET 10), Entity Framework Core, Npgsql, RabbitMQ.Client, SignalR |
| Database | PostgreSQL 16 |
| Broker | RabbitMQ 3.13 |
| Frontend | React 19, TypeScript, Vite, Leaflet, SignalR client, Tailwind CSS |
| Edge and observability | NGINX, Prometheus, Grafana |
| Deployment | Docker Compose (8 services) |

## Gateway and observability

- **NGINX** is the single public entry point. It terminates local HTTPS, routes browser traffic to the frontend and API, supports SignalR WebSockets, and applies request and connection limits before traffic reaches the API.
- **Prometheus** scrapes private API metrics every 10 seconds: request rate, request duration, in-progress requests, process memory and API reachability.
- **Grafana** is preconfigured with the `Flight Intelligence API` dashboard. Monitoring ports are bound to localhost and are not exposed through NGINX.

## Setup

Requirements: Docker with Compose v2 and sufficient free disk space for images, the roughly 1 GB training dataset, and growing simulation data. The worker uses CPU-only PyTorch; no NVIDIA GPU is required.

1. Restore the versioned training-data release asset. The trained GRU checkpoint is in `models/trajectory_gru_best.pt`; the release asset supplies the matching `train.parquet`, `validation.parquet` and `test.parquet` files. Install and sign in to the [GitHub CLI](https://cli.github.com/) once, then run:
   ```powershell
   gh auth login
   .\scripts\restore_release_data.ps1
   ```
   This verifies the downloaded archive before extracting it. Then run `./scripts/bootstrap.ps1` to build the images, copy the data and model files into Docker volumes, and start the services. Existing populated volumes are preserved. For a small illustrative alternative that does not reproduce the calibrated release dataset, run:
   ```sh
   python -m pip install -r requirements.txt
   python scripts/build_demo_splits.py
   ```
   The generator requires a new output directory and refuses to overwrite existing data. Its generic simulated routes and small sample are intended for demonstration; they differ from the original GRU training corpus and change the normalization and HGB fitted at startup. See [synthetic data documentation](docs/SYNTHETIC_TRAJECTORIES.md).
2. Create the environment file (optional overrides for database and broker passwords):
   ```sh
   cp .env.example .env
   ```
3. Run `./scripts/bootstrap.ps1` from PowerShell. A plain Compose start does not populate the data and model volumes on a new machine.
4. Open:
   - Map: https://localhost
   - API reference: https://localhost/swagger
   - RabbitMQ: http://localhost:15672
   - Grafana: http://localhost:3000
   - Prometheus: http://localhost:9090

The local HTTPS certificate is self-signed, so the browser will show a certificate warning on first use. This is expected for local development.

The first start takes a few minutes while the worker scans the training data and fits HGB. On a fresh installation, a trusted release checkpoint is date-rebased to the machine's current UTC time, so the map begins with a populated world rather than a fixed December snapshot. Later starts use the local durable checkpoint and resume from exactly where that installation stopped. Set `SIMULATION_START_DATE=YYYY-MM-DD` in `.env` only when you deliberately want a fixed base date; doing so starts a deterministic fresh world instead of installing the release template.

Stop with `docker compose stop` and resume with `docker compose start`. `docker compose down -v` deletes the database and the checkpoint.

## Tests

From the repository root:

```sh
(cd notebooks/v6_simulation && python -m unittest discover -s tests)
(cd frontend && npm test)
```

## Versions

- [`v1`](https://github.com/Vivan-23/flight-intelligence/tree/v1) preserves the original baseline.
- [`v2`](https://github.com/Vivan-23/flight-intelligence/tree/v2) preserves the traffic-control and recovery milestone.
- [`v3`](https://github.com/Vivan-23/flight-intelligence/tree/v3) is the current release, including the NGINX gateway, map fixes, Prometheus and Grafana.

The `main` branch is intentionally a lightweight project landing page. Clone a version branch to run the application.
