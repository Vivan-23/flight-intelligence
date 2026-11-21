# Flight Intelligence

Flight Intelligence simulates scheduled airline traffic and displays it on a live map. Select an aircraft to inspect its altitude, speed and recorded path, or replay a point in the simulation's history. The timetable, disruptions and aircraft positions are synthetic. All simulation times are UTC.

## Download

On the GitHub repository page, select **Code** and **Download ZIP**, then extract the archive. For a Git checkout, copy the HTTPS address from the same menu and use it with `git clone`. Open a terminal in the directory containing `docker-compose.yml`.

## Try the scheduler

With Python 3.12, run these commands from the repository root. This example builds and validates a week of flights using only the Python standard library.

```sh
cd notebooks/v6_simulation
python -c "from v6_simulation import build_base_week, validate_schedule; flights = build_base_week('2026-12-07'); print(len(flights), validate_schedule(flights, week=1).ok)"
cd ../..
```

Expected output is `1204 True`. To see aircraft move in the browser, run the full application below.

## Run the live map

1. **Install the prerequisites.** Use Docker with Linux containers and Compose v2 with GPU support. The simulation image uses CUDA 12.8 and requires a compatible NVIDIA GPU and driver accessible to Docker. Allow room for the worker image (about 12 GB unpacked in the reference build), its dependencies and the database. Internet access is required for the first build and model download.

2. **Prepare the trajectory data.** The worker needs the GRU checkpoint at `models/trajectory_gru_best.pt` and three compatible files named `train.parquet`, `validation.parquet` and `test.parquet` in `data/gold/synthetic/`. The reference dataset is a separate asset. The [data guide](docs/SYNTHETIC_TRAJECTORIES.md) explains how to generate compatible splits from the required calibration data.

3. **Configure model access.** Copy the root `.env.example` to `.env`. In PowerShell use `Copy-Item .env.example .env`. On Linux use `cp .env.example .env`. Set `TABPFN_TOKEN` in that file to a valid model-access token. The token belongs in the local `.env` file. [Prior Labs account](https://ux.priorlabs.ai)

4. **Build and start the services.**

   ```sh
   docker compose config --quiet
   docker compose up -d --build
   docker compose ps
   docker compose logs --tail 50 simulation
   ```

   PostgreSQL and RabbitMQ should report healthy. The worker loads the GRU, fits its tabular models and registers flights before it publishes positions. The API can respond while the map is still empty.

5. **Open and verify the map.** The health endpoint should return `"status":"ok"`. On the map, watch the simulation clock advance, select a moving aircraft and check its recorded path. [Flight map](http://localhost:5173) · [API health](http://localhost:8080/health) · [API reference](http://localhost:8080/swagger)

6. **Stop and resume.** Run `docker compose stop` to pause the application and `docker compose start` to resume the same containers. PostgreSQL stores telemetry history in a named volume. The worker stores its checkpoint in a separate volume.

## How it works

| Component | Responsibility |
| --- | --- |
| Python simulation | Generates schedules, applies disruptions and seeds each departing flight with 30 positions. A shared clock advances active flights in 10-second steps. |
| Trajectory models | A GRU predicts the next aircraft state. HistGradientBoosting and TabPFN estimate vertical rate, acceleration and turn rate. The current phase controller overwrites these learned outputs before position integration, so the displayed trajectory follows deterministic guidance. |
| RabbitMQ and PostgreSQL | RabbitMQ carries aircraft updates. The API writes the latest state and trajectory history to PostgreSQL and handles redelivery. |
| ASP.NET Core API | Serves flights, history and simulation controls. SignalR sends committed state updates to connected clients. |
| React frontend | Renders the Leaflet map, aircraft details, replay controls and airport schedules. Nginx serves the production build. |

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Compose asks for `TABPFN_TOKEN` | Verify the root file is named `.env` and the value is populated. For model-access errors after startup, verify access through the provider. |
| The worker reports a missing Parquet file or checkpoint | Check all three split filenames under `data/gold/synthetic/` and the GRU checkpoint under `models/`. These directories are mounted from the host. |
| Docker cannot select a GPU | Enable NVIDIA GPU access for the Linux Docker engine and confirm the host driver supports the worker image. The scheduler example above also runs on CPU. |
| The API responds but the map is empty | Inspect `docker compose logs --tail 100 simulation` for setup errors or advancing ticks. Open the map on the Docker host because the frontend calls `localhost:8080`. |

## Documentation

- [Simulation and worker commands](notebooks/v6_simulation/README.md)
- [Frontend development](frontend/README.md)
- [Architecture, model details and recovery](PROJECT_HANDOFF.md)
- [Synthetic trajectory data](docs/SYNTHETIC_TRAJECTORIES.md)
- [Observed data pipeline](docs/DATA_PIPELINE.md)
