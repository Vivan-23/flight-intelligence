# Flight Intelligence — v1

A simulated flight tracking application: V5/V6 Python flight simulator, RabbitMQ, .NET API, PostgreSQL, SignalR and React/Leaflet frontend. All flight positions are simulated.

## Prerequisites

- Docker Desktop with Compose and NVIDIA GPU support, NVIDIA driver and sufficient VRAM; the simulation image includes CUDA PyTorch.
- Node.js and npm for the frontend.
- A TabPFN token and access to the required model weights.
- **ML dataset:** The three required parquet files are included as split ZIP parts in `data/ml-dataset/` (approximately 1 GB). The included checkpoint is `models/trajectory_gru_best.pt`. The generator itself also depends on separately sourced reference data; see `docs/SYNTHETIC_TRAJECTORIES.md`.

## Run

Copy `.env.example` to `.env` and set your own token and database/broker passwords. From the repository directory, restore the checksummed dataset (the script refuses to overwrite existing files):

```powershell
python scripts/restore_ml_data.py
docker compose up -d --build
cd frontend
npm ci
npm run dev
```

### Resume the saved simulation instead of starting fresh

For a new clone, first restore the checked-in database plus V6 checkpoint
snapshot, then start the stack. The restore script deliberately refuses to
overwrite an existing database.

```powershell
python scripts/restore_ml_data.py
.\scripts\restore_runtime_snapshot.ps1
docker compose up -d --build
cd frontend
npm ci
npm run dev
```

Dashboard: http://localhost:5173/ · Map: http://localhost:5173/#map · API/Swagger: http://localhost:8080/swagger/index.html

The simulator loads its shared models before publishing; check `docker compose logs -f simulation`. Current Compose configuration starts a reproducible randomized week-2 scenario across 45 Indian airports at 10 simulated seconds per tick. The worker writes a checkpoint to its Docker volume and resumes the saved simulation world after a worker restart. A fresh clone without that volume starts a new run from the configured simulation date.

## Database

A PostgreSQL custom-format snapshot of the current development database is provided as `database/snapshot.dump`. It contains the database schema and simulated records, including historical runs, queue inbox entries and trajectories. The last durable V6 checkpoint is in `runtime-snapshot/checkpoint.pkl`. For a fresh local installation, use `scripts/restore_runtime_snapshot.ps1`; it restores both pieces in the correct order and refuses to overwrite existing data. For a fresh empty installation without the snapshot, the .NET API creates its schema using `EnsureCreated` and the worker provisions simulation reference data. No EF migrations are currently supplied.

## Validation and limitations

Frontend: `cd frontend; npm ci; npm test; npm run build`. Simulation tests: `python -m unittest discover -s notebooks/v6_simulation/tests` in an environment with the worker dependencies.

The worker is sequential. The system has not been demonstrated to sustain a 50-flight update rate. It publishes next-state observations, not a future forecast horizon. Some historic simulated trajectories and model phase labels have known issues; see `docs/data-audit-2026-11-07.md`. Retention, scalable ingestion, model validation and restart/run isolation remain future work.

## Branches

`v1` is the baseline snapshot; continue development on `main` and create a future `v2` when ready. Never commit secrets or local raw datasets.

## Simulation controls

Open `http://localhost:5173/#control` while the control-enabled worker is running. You can add a scheduled flight (including experimental international routes), delay or cancel an individual flight before departure, or apply a weather-related delay to upcoming departures at an airport. The panel displays queued, processing, applied, rejected, and abandoned requests, plus paginated generated weekly events. Commands are processed at simulation tick boundaries and can wait while model inference runs. The worker creates a new V5 seed for each custom or rescheduled flight. Applied operational changes and generated weekly events are recorded in PostgreSQL.

Weather is an explicit schedule rule: it delays upcoming departures in the selected window. It does not directly change an airborne trajectory and the V5 model is not trained to interpret weather. International paths and seed dynamics are experimental and require validation.

The default schedule uses `--week 2 --traffic-multiplier 4`, which yields approximately 51 airborne flights averaged over operating hours in the baseline, with peaks around 86. Real tick throughput is not guaranteed at this load. Events are generated for the selected seven-day scenario at startup; the worker does not automatically roll into another week. Restarting the worker creates a new run rather than resuming the previous one. Pending commands from a replaced run are marked abandoned and applied controls are not replayed. Saved observations and event records remain in PostgreSQL.

Live aircraft icons interpolate between observed points and may use a bounded display-only estimate for up to 30 real seconds without an update. The estimate does not become an ML prediction or a saved trajectory point. PostgreSQL data grows over time; no retention policy or automatic backup has been configured.

The control API is unauthenticated and intended for local development; Compose binds the API and RabbitMQ management ports to localhost. Add authentication and deployment-grade access controls before exposing the service to a network.

### Simulation recovery

The worker periodically saves a checkpoint in the `simulation_state` Docker volume and restores it after a normal worker restart. This preserves the generated schedule, current V5 realtime states, simulation clock and command state for the local Docker installation. The volume is intentionally not committed to Git; a clean clone can reproduce the application and its ML data, but not the transient live simulation moment unless you also restore `database/snapshot.dump` and the Docker volume.

