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

Dashboard: http://localhost:5173/ · Map: http://localhost:5173/#map · API/Swagger: http://localhost:8080/swagger/index.html

The simulator loads its shared models before publishing; check `docker compose logs -f simulation`. Current Compose configuration starts a deterministic week-1 schedule at 10 simulated seconds per tick. A simulation restart starts from its configured start date, not a saved clock checkpoint; existing later states may appear newer than restarted output.

## Database

A PostgreSQL custom-format snapshot of the current development database is provided as `database/snapshot.dump`. It contains the database schema and current simulated records, including historical runs, queue inbox entries and trajectories. To restore it, use a **new, empty database** with PostgreSQL 16 and `pg_restore --no-owner --no-acl -d <empty_database> database/snapshot.dump`. Do not restore into an existing database unless you have independently backed it up and intend to replace or merge its contents. For a fresh empty installation without the snapshot, the .NET API creates its schema using `EnsureCreated` and the worker provisions simulation reference data. No EF migrations are currently supplied.

## Validation and limitations

Frontend: `cd frontend; npm ci; npm test; npm run build`. Simulation tests: `python -m unittest discover -s notebooks/v6_simulation/tests` in an environment with the worker dependencies.

The worker is sequential. The system has not been demonstrated to sustain a 50-flight update rate. It publishes next-state observations, not a future forecast horizon. Some historic simulated trajectories and model phase labels have known issues; see `docs/data-audit-2026-11-07.md`. Retention, scalable ingestion, model validation and restart/run isolation remain future work.

## Branches

`v1` is the baseline snapshot; continue development on `main` and create a future `v2` when ready. Never commit secrets or local raw datasets.

## Higher traffic scenario (main)

The simulator supports `--traffic-multiplier` from 1 to 8. `6` produces approximately 47 airborne scheduled flights averaged over operating hours in the deterministic base week, but peaks near 78 and includes quieter periods. This is a schedule target, not a measured throughput guarantee. Use a new `--run-prefix` and a start date later than saved runs when testing; otherwise existing flight IDs and latest-state timestamps can collide. Week 1 is recommended for this test because later randomized weeks reference base-flight rows. The default Compose run remains at multiplier 1 until the higher-load GPU run is benchmarked.

Example worker arguments: `--week 1 --start-date 2026-11-30 --traffic-multiplier 6 --run-prefix traffic50 --realtime-ticks 0`. The simulation currently processes flights sequentially; 50 active flights may greatly increase latency.

## Historical playback

Open http://localhost:5173/#history to choose a recorded UTC date/time, scrub the timeline, or play recorded snapshots. The API returns only the latest position per flight from the preceding 20 simulated seconds; gaps are shown as empty. Historical dates are simulation timestamps, and data predating history collection cannot be reconstructed. The endpoint currently limits a snapshot to 2,000 flights; larger workloads need a scalable paging strategy and load testing.

