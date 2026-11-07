# Flight Intelligence — v1

A simulated flight tracking application: V5/V6 Python flight simulator, RabbitMQ, .NET API, PostgreSQL, SignalR and React/Leaflet frontend. All flight positions are simulated.

## Prerequisites

- Docker Desktop with Compose and NVIDIA GPU support, NVIDIA driver and sufficient VRAM; the simulation image includes CUDA PyTorch.
- Node.js and npm for the frontend.
- A TabPFN token and access to the required model weights.
- **External dataset required:** supply `data/gold/synthetic/train.parquet`, `validation.parquet`, and `test.parquet`. These files are approximately 1 GB in the original environment and are not included. The synthetic-data generator depends on separately sourced gold reference data; see `docs/SYNTHETIC_TRAJECTORIES.md` and `docs/DATA_PIPELINE.md`. Rebuilding them from scratch requires that reference data and is not a one-command process. The included checkpoint is `models/trajectory_gru_best.pt`.

## Run

Copy `.env.example` to `.env`, set your own token and database/broker passwords, and place the dataset files at the paths above. From the repository directory:

```powershell
docker compose up -d --build
cd frontend
npm ci
npm run dev
```

Dashboard: http://localhost:5173/ · Map: http://localhost:5173/#map · API/Swagger: http://localhost:8080/swagger/index.html

The simulator loads its shared models before publishing; check `docker compose logs -f simulation`. Current Compose configuration starts a deterministic week-1 schedule at 10 simulated seconds per tick. A simulation restart starts from its configured start date, not a saved clock checkpoint; existing later states may appear newer than restarted output.

## Database

A PostgreSQL custom-format snapshot of the current development database is provided as `database/snapshot.dump`. It contains the database schema and current simulated records, including historical runs, queue inbox entries and trajectories. To restore it, use a **new, empty database** with PostgreSQL 16 and `pg_restore --no-owner --no-acl -d <empty_database> database/snapshot.dump`. Do not restore into an existing database unless you have independently backed it up and intend to replace or merge its contents. For a fresh empty installation without the snapshot, the .NET API creates its schema using `EnsureCreated` and the worker provisions simulation reference data. No EF migrations are currently supplied.

## Validation and limitations

Frontend: `cd frontend; npm ci; npm test; npm run build`. Simulation tests: `python -m unittest discover -s notebooks/v6_simulation/tests` in an environment with the worker dependencies.

The worker is sequential. The system has not been demonstrated to sustain a 50-flight update rate. It publishes next-state observations, not a future forecast horizon. Some historic simulated trajectories and model phase labels have known issues; see `docs/data-audit-2026-11-07.md`. Retention, scalable ingestion, model validation and restart/run isolation remain future work.

## Branches

`v1` is the baseline snapshot; continue development on `main` and create a future `v2` when ready. Never commit secrets or local raw datasets.
