# Flight Intelligence architecture and operations

Implementation reference for the simulation worker, trajectory models, API, frontend and Docker services. For installation, see the [project setup guide](README.md).

## Contents

- [Purpose and current state](#purpose-and-current-state)
- [End to end architecture](#end-to-end-architecture)
- [Repository map](#repository-map)
- [ML inputs and data provenance](#ml-inputs-and-data-provenance)
- [Model feature contract](#model-feature-contract)
- [GRU trajectory model](#gru-trajectory-model)
- [HistGradientBoosting control specialists](#histgradientboosting-control-specialists)
- [TabPFN control specialists](#tabpfn-control-specialists)
- [Complete next-state calculation](#complete-next-state-calculation)
- [Critical ML audit findings](#critical-ml-audit-findings)
- [Seed generation in detail](#seed-generation-in-detail)
- [Separate V6 physics and TabPFN notebook](#separate-v6-physics-and-tabpfn-notebook)
- [Synthetic aviation world](#synthetic-aviation-world)
- [Main runner and notebook loading](#main-runner-and-notebook-loading)
- [World clock and recursive histories](#world-clock-and-recursive-histories)
- [Publishing and database flow](#publishing-and-database-flow)
- [Checkpoints and recovery](#checkpoints-and-recovery)
- [Live control commands](#live-control-commands)
- [Backend architecture](#backend-architecture)
- [Frontend architecture](#frontend-architecture)
- [Docker implementation](#docker-implementation)
- [Startup and operation runbook](#startup-and-operation-runbook)
- [Tests and reproducible audit](#tests-and-reproducible-audit)
- [Reference run](#reference-run)
- [Existing audit and research documents](#existing-audit-and-research-documents)
- [Known limitations](#known-limitations)

## Purpose and current state

Flight Intelligence combines a synthetic aviation world, a Python trajectory worker, a PostgreSQL-backed .NET API, RabbitMQ messaging, and a React map. The main running path generates simulated aircraft observations and persists them for live display and history inspection.

The ML implementation lives primarily inside a Jupyter notebook that the worker executes as Python during startup. The active design loads one trained GRU and fits three HistGradientBoosting regressors and three TabPFN regressors. Deterministic guidance and physical constraints then produce aircraft motion.

**Model influence (updated 21 November 2026).** Guidance now treats the blended learned controls as bounded residuals on top of a nominal controller, so model predictions change the integrated next state. Residual authority shrinks with distance to destination and is zero in the arrival phase. The turn residual also fades out as heading error grows. Predictive benefit over the guidance-only baseline is still unmeasured; see the audit findings below.

The [reference run](#reference-run) records a complete system check from 20 November 2026. The worker uses Python 3.12 and CUDA-enabled PyTorch, the API targets .NET 10, and the browser client uses React, TypeScript, Leaflet and SignalR.

## End to end architecture

```mermaid
flowchart LR
    D[Training Parquet and GRU checkpoint] --> W[Python V5 and V6 worker]
    S[Schedule and stochastic scenarios] --> W
    W -->|Provision catalogue over HTTP| A[ASP.NET Core API]
    W -->|Confirmed state events| Q[RabbitMQ]
    Q --> C[Backend state consumer]
    C --> P[(PostgreSQL)]
    C -->|After commit| H[SignalR hub]
    P --> A
    A -->|REST snapshots and history| F[React and Leaflet]
    H -->|flightStateUpdated| F
    F -->|Control commands| A
    A -->|Run-specific queue| Q
    Q --> W
    W <--> K[Durable simulation checkpoint]
```

The worker owns the simulated world clock, flight histories, trajectory model objects, scheduling changes, and control application. The API owns database access and browser-facing endpoints. Queued state events reach PostgreSQL through the backend consumer. The frontend combines REST snapshots with SignalR updates.

A state observation here is generated telemetry from the simulator. Its presence in the database does not establish that a physical aircraft was observed by a live aviation provider.

## Repository map

| Path | Responsibility |
|---|---|
| `docker-compose.yml` | Five-service local application and persistent volumes |
| `.dockerignore` | Excludes secrets, dependencies, local model/data mounts, and generated files from build context |
| `requirements.worker.txt` | Worker dependency pins |
| `requirements.txt` | Smaller historical data-pipeline dependency list |
| `notebooks/trajectory_generation_v5_realtime_live.ipynb` | Active GRU, tabular specialists, guidance, integration, batch generation, realtime model state |
| `notebooks/V6_Physics_TabPFN_Flight_Trajectory.ipynb` | Separate physics-plus-TabPFN residual forecasting experiment |
| `notebooks/v6_simulation/run_v6.py` | Main worker entry point and V5 notebook loader |
| `notebooks/v6_simulation/v5_seed_builder.py` | Converts a scheduled flight into the 30-row V5 seed |
| `notebooks/v6_simulation/v6_simulation/` | Scheduling, randomization, validation, engines, publishing, controls, recovery |
| `notebooks/v6_simulation/tests/` | Simulation tests |
| `models/` | Saved GRU and normalization/metadata artifacts, plus older model versions |
| `data/gold/synthetic/` | The three Parquet splits consumed by the active notebook |
| `scripts/` | Collection, cleaning, dataset construction, audits, and older API checks |
| `FlightIntelligenceBackend/FlightIntelligenceBackend/` | API source, controllers, DTOs, services, EF mappings, messaging, realtime hub |
| `frontend/src/` | Active map application, data store, controls, history, detail pages |
| `frontend/tests/` | Vitest frontend tests |
| `docs/` | Dataset notes, earlier airport audit, ML research report, audit evidence, screenshot |

### Main simulation modules

| Module under `notebooks/v6_simulation/v6_simulation/` | Purpose |
|---|---|
| `config.py` | Airport catalogue, directed routes, scenario defaults |
| `schemas.py` | `FlightInstance` dataclass |
| `scheduler.py` | Deterministic recurring base week and temporal tail allocation |
| `randomizer.py` | Weather, congestion, operations, cancellations, delays, extras |
| `route_capacity.py` | Directed-route serialization and aircraft turnaround reservations |
| `simulation.py` | `build_seven_weeks`, validation reports, export helper |
| `validator.py` | Structural schedule errors and airport-load warnings |
| `engine.py` | Generic recursive flight state, timestamp extraction, rolling histories |
| `scheduled_engine.py` | Active schedule-aware fixed 10-second world clock |
| `v5_realtime_adapter.py` | Converts notebook realtime states into the V6 predictor callback |
| `backend_publisher.py` | HTTP catalogue provisioning and optional direct state publishing |
| `rabbitmq_publisher.py` | Confirmed durable publication of flight-state events |
| `control_agent.py` | Run lease, command queue, command execution, recovery of applied changes |
| `checkpoint.py` | Capture, atomic save, signature validation, restore |
| `bootstrap_recovery.py` | Approximate migration of a pre-checkpoint run from database telemetry |
| `v5_adapter.py` | Sequential batch adapter to a supplied V5 generator |
| `realtime.py`, `api.py`, `server.py` | Alternative buffered-world and FastAPI interfaces |
| `run_realtime.py` | Lightweight recursive demonstration using a representative predictor |

The Compose application enters through `run_v6.py` and the .NET API. The alternative FastAPI and lightweight demonstration paths have their own contracts and dependencies.

## ML inputs and data provenance

### Current data files

The live notebook sets `DATA` to `PROJECT / "data" / "gold" / "synthetic"`. It requires all three files during startup, including in live mode.

| Split | Trajectories measured on 20 November | Rows | Approximate file size |
|---|---:|---:|---:|
| `train.parquet` | 7,000 | 4,679,549 | 675.38 MiB |
| `validation.parquet` | 1,500 | 997,352 | 143.43 MiB |
| `test.parquet` | 1,500 | 1,006,999 | 144.29 MiB |

The split audit found zero shared trajectory IDs between any pair of splits. All 6,683,900 inspected rows had `source_type=synthetic`. Noninitial sample intervals were 20 seconds. Each trajectory contributes one initial row with a zero delta-time field.

The active GRU metadata reports the same trajectory counts. That agreement supports the file inventory, while complete training provenance still needs a manifest tying the checkpoint to exact dataset hashes and normalization.

The runtime reads Parquet batches of approximately 25,000 rows, resolves schema aliases, computes track sine and cosine, and drops rows missing the model features. It accepts `vertical_rate_fpm` or `vertical_speed_fpm`, and `phase` or `phase_of_flight`, then normalizes names for inference.

### Historical observed-data pipeline

`docs/DATA_PIPELINE.md`, `docs/DATASET.md`, and `scripts/build_ml_gold_dataset.py` describe an earlier observed-data path built from AeroDataBox airport FIDS snapshots. The clean processed inputs are `trajectory_points_international.csv` and `trajectory_points_indian.csv`. The combined legacy `trajectory_points.csv` has a documented Indian header-shift corruption.

The gold builder validates coordinates and timestamps, retains rejected rows, deduplicates observations, derives consecutive-point kinematics, builds trajectory metadata, and assigns trajectory-level chronological 70/15/15 splits. The available real observations are sparse airport snapshots, which limit their suitability for dense full-flight evaluation.

`scripts/generate_synthetic_trajectories.py` implements numerical trajectories with departure, climb, cruise, descent, approach, and arrival phases. It calibrates route, aircraft, altitude, and speed distributions against reference data, uses great-circle geometry with stochastic corridor deviations, derives consistent motion features, checks feasibility heuristics, and writes split and validation artifacts. `scripts/audit_synthetic_trajectories.py` supports validation of that generated data.

Some historical documentation describes 1,000 trajectories sampled every 60 seconds. The current loaded files were measured as 10,000 trajectories sampled every 20 seconds. Use the inspected files and saved audit evidence when documenting the current runtime.

Additional scripts such as `build_trajectories.py`, `clean_trajectories.py`, `build_trajectory_points_from_snapshots.py`, `normalize_indian_trajectories.py`, `fix_trajectory_csv.py`, and `analyze_snapshot_overlap.py` support earlier data preparation. `build_final_gold_dataset.py` describes provider enrichment and target preparation involving AirLabs and FlightAware. Their inputs, configuration, provider access, and quota assumptions need checking before use. The active synthetic worker can run using the local splits and artifacts.

## Model feature contract

The GRU feature order is positional and must agree across training, normalization, seeds, inference, and checkpoint recovery.

| Index | Feature | Units or representation |
|---:|---|---|
| 0 | `latitude` | Decimal degrees |
| 1 | `longitude` | Decimal degrees |
| 2 | `altitude_ft` | Feet |
| 3 | `ground_speed_kt` | Knots |
| 4 | `vertical_rate_fpm` | Feet per minute |
| 5 | `acceleration_kt_per_sec` | Knots per second |
| 6 | `turn_rate_deg_per_sec` | Degrees per second |
| 7 | `track_sin` | Sine of heading angle in radians |
| 8 | `track_cos` | Cosine of heading angle in radians |

A model input window has shape `[30, 9]`. The notebook adds a batch dimension for `[1, 30, 9]` and predicts a nine-element next-state vector. Metadata such as trajectory ID, UTC timestamp, destination ICAO, phase, and track in degrees accompanies the physical features outside this tensor.

All schedule and telemetry timestamps use timezone-aware UTC. Frontend local-time labels are display conversions. Coordinates are in degrees, speed in knots, distance in kilometres, altitude in feet, and vertical rate in feet per minute. The conversion from knots to kilometres per second is `knots * 1.852 / 3600`.

## GRU trajectory model

### Architecture and checkpoint

The notebook defines `TrajectoryGRU` with these layers.

1. `nn.GRU` with input size 9, hidden size 256, two layers, batch-first layout, and dropout 0.10.
2. Select the recurrent output at the final input timestep.
3. `LayerNorm(256)`.
4. `Linear(256, 256)` followed by GELU and dropout 0.10.
5. `Linear(256, 9)`.

`models/trajectory_gru_best.pt` is loaded into that architecture. The loader accepts a checkpoint dictionary containing `state_dict` or a raw compatible state dictionary. The model is switched to evaluation mode. Predictions run with gradients disabled. On CUDA, the notebook uses float16 autocasting and converts results back to float32 for physical denormalization.

The metadata file is `models/trajectory_gru_metadata.json`. It records a 30-point window, one-step horizon, the nine features, the split counts above, and best normalized validation loss `0.005899321628743717`. The live runner loads this checkpoint. Original optimizer state, training hyperparameters beyond the visible inference architecture, and a complete training execution history are not recorded in the checkpoint metadata.

Older artifacts exist under `models/trajectory_v2/`, `models/trajectory_v3/`, and `models/v4_normalization.json`. The active checkpoint is selected explicitly by the live notebook's `BEST` path. Inspect the older artifacts independently if a task requires reproducing those versions.

### Normalization

`streaming_stats` calculates a mean and standard deviation per feature from the training Parquet batches. It derives population variance from sums and squared sums, floors numerical variance, and guards tiny standard deviations. Inference applies `(window - MEAN) / STD`. Predictions return to physical units through `prediction * STD + MEAN`.

The notebook attempts to save the computed values in `models/v5_normalization.json`. The Docker model mount is read-only, so a handled write error leaves those values in memory. The existing normalization file is an artifact, while the current startup computation supplies runtime `MEAN` and `STD`. Any checkpoint replacement needs matching feature order and training normalization.

The GRU receives 30 historical states and produces a next state. Destination context is added by the tabular specialists and guidance functions, outside the GRU's nine input features.

## HistGradientBoosting control specialists

The active notebook uses scikit-learn `HistGradientBoostingRegressor`, abbreviated HGB. There are three independent models in `hgb_models`, keyed by the three control targets.

| Target | Purpose in the intended design |
|---|---|
| `vertical_rate_fpm` | Propose a climb or descent rate |
| `acceleration_kt_per_sec` | Propose speed change per second |
| `turn_rate_deg_per_sec` | Propose heading change per second |

Each HGB model is fitted during worker startup with `max_iter=300`, `learning_rate=0.05`, `max_leaf_nodes=31`, `l2_regularization=1.0`, and `random_state=42`. The notebook uses ordinary scikit-learn fitting and prediction for these models.

### Shared tabular feature vector

The specialists use 12 features, in the following order.

```text
latitude
longitude
altitude_ft
ground_speed_kt
vertical_rate_fpm
acceleration_kt_per_sec
turn_rate_deg_per_sec
track_sin
track_cos
distance_to_destination_km
bearing_error_sin
bearing_error_cos
```

Destination coordinates come from the airport database during example construction. Distance uses haversine geometry. The heading error is the wrapped difference between desired destination bearing and current track. Its sine and cosine avoid a discontinuity at 0 and 360 degrees.

`make_tabular_examples` normalizes the schema, sorts each batch by trajectory and UTC time, derives destination features, and shifts each control target by minus one within its trajectory to construct the next observed target. It removes invalid or missing values. Rows without a subsequent target in that batch are discarded.

The notebook collects examples from sequential training batches until at least 50,000 usable rows are available, then takes the first 50,000. Consequently, this training pool is a prefix of the streamed training data. A future sampling revision should consider coverage across trajectories, routes, and phases. Batch boundaries can also remove otherwise usable neighbouring pairs.

## TabPFN control specialists

TabPFN is the prior-data fitted network component. The runtime uses `TabPFNRegressor` from the pinned `tabpfn` package and constructs three regressors for the same three control targets and the same 12 input features.

The training context is a deterministic random sample of up to 5,000 rows drawn from the 50,000-row tabular pool, with `random_state=42`. Each specialist is fitted once during startup and reused across flights. The context fitting uses a pretrained tabular foundation model. The runner does not train the underlying foundation model from scratch.

`TABPFN_TOKEN` must exist in the process environment. The notebook also searches upward for `.env` through python-dotenv and loads it with overriding enabled. Its preflight prints token presence and package information while keeping the token value out of that message. Docker supplies the token at container runtime.

The configured device is CUDA when available. Shared model instances avoid loading a separate specialist set for every simulated aircraft. Model downloads and caches can affect cold startup. The current Compose file has no dedicated persistent TabPFN or Hugging Face cache volume.

### Prediction cadence and per-flight cache

The intended combination is computed separately for each control.

```text
control = 0.50 * GRU control
        + 0.30 * cached TabPFN control
        + 0.20 * HGB control
```

The GRU and HGB are evaluated at each model-generated next-state step. TabPFN refreshes less frequently, with its latest prediction held in `tabpfn_cache`. A cache contains the last refresh step and a dictionary of predictions for all three controls.

The notebook's default interval is 25 steps. The CLI default in `run_v6.py` is 75. The active Compose command overrides that to 1,200 steps. At a 10-second live timestep, 1,200 steps equals 200 simulated minutes.

`run_scheduled_realtime` initially fills each flight's empty cache using HGB predictions. It sets future refresh offsets across the scheduled state set to spread expensive TabPFN calls. The first offset begins after a warmup of up to 30 model steps, and later offsets span the chosen interval. A flight can therefore use an HGB-initialized cache for a substantial part of its life. Count genuine TabPFN calls per flight when describing ensemble participation.

The primary notebook helper reads module-global `TABPFN_INFERENCE_INTERVAL`. The realtime runner sets that global in the executed notebook namespace. The interval argument accepted by the realtime update function alone does not fully describe the active refresh mechanism. Any refactor should keep that dependency visible until the helper accepts an explicit interval.

## Complete next-state calculation

The active model path is `predict_multimodel_next_state`.

1. Normalize the latest 30 physical rows.
2. Execute the GRU and denormalize its nine outputs.
3. Build current-state and destination features for the tabular specialists.
4. Refresh TabPFN if due and predict current HGB controls.
5. Blend the three model contributions for vertical rate, acceleration, and turn rate.
6. Write those three blended controls into the proposed GRU state.
7. Call `apply_phase_guidance`.
8. Call `constrain_state`.
9. Call `advance_position` to propagate latitude and longitude.
10. Return the resulting physical state and phase label.

### Deterministic guidance

`get_flight_phase` uses distance to destination. Although it accepts altitude, the current function's branches use distance only.

| Distance to destination | Label |
|---|---|
| Greater than 300 km | `enroute` |
| Greater than 100 km through 300 km | `terminal` |
| Greater than 50 km through 100 km | `descent` |
| Greater than 15 km through 50 km | `approach` |
| 15 km or less | `arrival` |

`target_altitude_for_distance` specifies a synthetic profile. Above 300 km it targets 34,000 ft. Linear segments connect 34,000 ft at 300 km to 24,000 ft at 100 km, 12,000 ft at 50 km, 4,000 ft at 15 km, 1,500 ft at 5 km, and zero at the destination.

The target-speed function uses a phase-dependent clipped or interpolated profile. Enroute speed is clipped to 400–470 kt. Other branches use interpolation tables or an arrival target of 140 kt. Some interpolation intervals differ from the phase thresholds, so values can be clamped to an interpolation endpoint. Check the function directly before changing those profiles.

`destination_turn_controller` wraps heading error into approximately minus 180 to 180 degrees. It has a 0.75-degree deadband, distance-dependent gains, and turn-rate limits ranging from 0.20 to 3.0 degrees per second. Close to the destination it increases capture response for larger heading errors.

`apply_phase_guidance` calculates desired vertical rate from altitude error and timestep, applies phase-dependent limits, computes acceleration toward target speed, integrates speed and altitude, and integrates heading from the desired turn. It replaces physical entries 2 through 8 in the proposed state.

### Hard bounds and propagation

| Parameter | Configured limit |
|---|---|
| Altitude | 0–43,000 ft |
| Flight speed | 120–520 kt |
| Acceleration | -0.12 through +0.08 kt/s |
| Vertical rate | -3,500 through +3,500 fpm |
| Turn rate | Absolute value at most 3 degrees/s |
| Earth radius | 6,371.0088 km |

`constrain_state` clips speed change according to timestep, reconstructs acceleration, integrates altitude from bounded vertical rate, recomputes vertical rate after altitude clipping, and limits wrapped heading change. Sine and cosine are rebuilt from the constrained heading.

`advance_position` derives track from sine and cosine and moves from the previous position by `speed_knots * 1.852 * dt_seconds / 3600` kilometres on the spherical geometry helper. It replaces entries 0 and 1.

### Arrival and batch timestep policy

Arrival requires all of these conditions on the current state.

- Destination distance at most 2 km.
- Altitude at most 1,500 ft.
- Speed between 120 and 180 kt.
- Absolute vertical rate at most 500 fpm.

This is a synthetic destination-capture criterion. It does not simulate rollout to a gate or a stationary aircraft.

The batch generator chooses 60-second steps far from the destination, 30-second steps within 100 km, 10-second steps within 15 km, and 5-second steps within the 2 km arrival radius. The live scheduled path supplies a fixed 10-second step. The batch generator has a maximum-step cap, normally 3,000, and returns a `reached` flag alongside its DataFrame. A nonempty returned trajectory can still have `reached=False`. `run_summary.json` must be read for destination-capture status.

## Critical ML audit findings

### Learned controls as bounded residuals (resolved 21 November 2026)

Until 20 November, `apply_phase_guidance` recalculated every control from the previous state and the destination, so model outputs had no effect on the final state. It now works as follows.

1. Compute nominal vertical rate, acceleration and turn rate as before.
2. Move each toward the learned value in `predicted[4:7]` by `LEARNED_RESIDUAL_GAIN * (learned - nominal)`, clipped to ±600 fpm, ±0.02 kt/s and ±0.5 deg/s.
3. Scale that residual by phase authority: enroute 1.0, terminal 0.75, descent 0.5, approach 0.25, arrival 0.
4. Scale the turn residual further by `1 - |heading error| / 30°`.
5. Apply the phase envelope, then integrate the final controls.

`scripts/audit_ml_architecture.py` now reports sensitivity both to extreme predictions and to plausible ones. `notebooks/v6_simulation/tests/test_ml_guidance.py` checks four things: learned controls change enroute motion, residuals stay bounded, arrival ignores the models, and constant adversarial controls cannot prevent destination capture.

Still open: a model-removal evaluation against held-out trajectories to show whether the ensemble improves accuracy over guidance alone.

### Time resolution (mitigated)

The GRU was trained on 20-second rows. `gru_input_window` now takes every `round(20 / dt)`-th row of uniformly spaced history, so a live 10-second run feeds the GRU 30 rows at 20-second spacing. Until 60 rows of live history exist, the oldest row is repeated at the front. The batch generator mixes timesteps of 60, 30, 10 and 5 seconds, so its strided window is only approximately uniform. The tabular specialists predict rates, which do not depend on the sampling interval.

### Timing, sampling, and state growth (resolved)

- `multimodel_controls` records TabPFN seconds and refresh counts. One reference flight measured 6 refreshes and 117 s of TabPFN time in a 129 s run on an RTX 4050 laptop GPU, about 19 s per refresh.
- The tabular pool is a uniform random sample from the whole training split, not a prefix of it.
- The live and batch V5 windows are capped at the rows one GRU window needs: 60 at 10 s and 120 at 5 s.
- Normalization statistics, the tabular sample and fitted HGB models are cached in `FLIGHT_MODEL_CACHE_DIR`. Compose sets this to `/app/state/model_cache`; locally it defaults to `models/cache/`. Cache keys include the dataset size and mtime. TabPFN is still fitted at startup.
- The TabPFN interval is passed explicitly through `realtime_update_flight` → `predict_multimodel_next_state` → `multimodel_controls`. It is now part of the checkpoint signature, because TabPFN output now shapes motion.
- Still open: weather events don't feed into trajectory inputs, and there is no aircraft-type performance model.

## Seed generation in detail

The active file is `notebooks/v6_simulation/v5_seed_builder.py`. The shorter word seed is used in two senses in this project. The random seed controls reproducibility. The V5 seed DataFrame supplies the model's physical history.

### Input resolution

`make_v5_seed(flight, seed=...)` accepts an object or mapping. Helper aliases resolve origin, destination, flight identity, and departure timestamp. ICAO values are stripped and uppercased. Time is parsed as UTC. If a timestamp is missing, the fallback uses the current UTC time, so reproducible experiments should always provide an explicit departure time.

Airport coordinates are first resolved from the V6 `AIRPORTS` catalogue and otherwise through airportsdata. Using the configured catalogue keeps the live seeds and destination definitions aligned. The haversine and bearing helpers compute route distance and initial track.

### Physical construction

The function creates exactly 30 rows with `REALTIME_SAMPLE_SECONDS=10`. Row zero is at actual departure. Row 29 is at departure plus 290 seconds. The seed begins as an airborne initialization near 500 ft and approximately 135 kt.

The departure profile uses route-distance-dependent profile durations of 15 minutes below 300 km, 22 minutes below 800 km, and 30 minutes for longer routes. The actual seed window remains 290 seconds. Those durations scale the departure-profile parameter.

For each row, the builder evaluates desired speed and vertical rate. The profile contains a smooth desired-speed increase and a declining climb-rate expression. When a random seed is supplied, it introduces a small bearing offset drawn with standard deviation 1 degree and small desired-speed noise. A local NumPy random generator makes repeated calls with the same complete flight input and seed reproducible.

After the first row, speed change is limited to the configured acceleration and deceleration bounds. Acceleration is derived from the actual speed difference divided by 10 seconds. Position advances using the average of previous and current speed. Altitude advances using the average of previous and current vertical rate, multiplied by `10 / 60`. Values are clipped to the configured bounds. Track is held along the seed bearing, turn rate is zero, and track sine and cosine are included.

The seed includes trajectory identity, UTC timestamps, destination, track in degrees, phase, and all nine model features. Every row currently receives phase `enroute`, including its departure climb.

### Verified example and runtime seeding

A VIDP to VABB example with random seed 42 produced identical repeated DataFrames. Maximum vertical integration residual was approximately `4.55e-13` ft under the implemented trapezoidal relation. Maximum acceleration residual was approximately `1.14e-15` kt/s. Its last altitude was approximately 7,263 ft. These values validate the numerical relations for the sampled example.

`run_v6.py` seeds flights using `args.seed + index` over the selected active list. Control-added or rescheduled flights use a stable identity-derived seed in the control agent. Record selected-flight ordering alongside the random seed when reproducing a run.

## Separate V6 physics and TabPFN notebook

`notebooks/V6_Physics_TabPFN_Flight_Trajectory.ipynb` is an independent residual-forecasting experiment. The Compose live worker loads the V5 notebook described above.

The V6 experiment expects a prepared CSV with trajectory identity, observation time, physical features, north/east/altitude targets, and `actual_horizon_min`. It cleans values, derives heading and time encodings, constructs past-only speed/heading/vertical-rate differences, and makes a trajectory-grouped train/test split through `GroupShuffleSplit`.

A constant-velocity baseline predicts north/east displacement from ground speed, heading, and horizon, plus altitude change from vertical speed and horizon. Three TabPFN models learn residual targets for north displacement, east displacement, and altitude change. The final predictions add those residuals to the physical baseline, so the learned values have a direct effect in that experiment.

The notebook prints MAE, median, P95, horizontal error, altitude error, and percentage improvement calculations. Those formulas are available in code. Fresh measured results require running a defined dataset through the notebook. If `actual_horizon_min` is determined by a future observation's availability, its inference-time meaning needs to be controlled to avoid hindsight information. A publication protocol also needs validation data and an untouched test design before tuning.

## Synthetic aviation world

### Network and defaults

The inspected catalogue has 45 domestic airports, 12 international airports, and 133 directed routes. International routes always connect to an Indian endpoint. International catalogue additions are connected to Delhi or Mumbai in alternating order, with links in both directions. Missing domestic inbound or outbound links are appended to the existing route list so older route IDs remain stable.

`Airport` records contain ICAO, name, coordinates, country, hourly capacity, and timezone. `Route` records contain route ID, endpoints, great-circle distance, and daily frequency bounds. Route IDs are formed as `R001`, `R002`, and so forth. Route frequency is two per day above 700 km and one otherwise before domestic traffic scaling.

`V6Config` contains these default stochastic settings.

| Setting | Default |
|---|---:|
| Traffic multiplier | 1 |
| Base week days | 7 |
| Flight cancellation probability | 0.035 |
| Flight delay probability | 0.42 |
| Maximum delay | 240 minutes |
| Extra-flight probability per day | 0.10 |
| Weather-event probability per day | 0.30 |
| Operational-event probability per day | 0.35 |
| Disaster probability per week | 0.10 |
| Congestion probability per airport/day | 0.18 |
| Maximum extras on a selected day | 12 |
| Airport capacity buffer field | 0.85 |
| Minimum aircraft turnaround | 45 minutes |
| Random seed | 42 |

These are configuration fields. Their effect is determined by each caller. For example, airport hourly capacity is evaluated as a warning by the schedule validator, and the presence of a capacity-buffer field does not imply a runway simulation.

### FlightInstance contract

`schemas.py` defines flight and base identities, scenario week and day index, origin and destination, scheduled and actual departure/arrival, status, airline, flight number, synthetic aircraft identity and model, distance, route ID, delay, weather and congestion severity, disruption, disaster, reroute flag, and extra-flight flag.

Schedule creation uses `SCHEDULED`, `EXTRA`, and `CANCELLED`. Live snapshots can expose `AIRBORNE` or `DELAYED` through the engine. REST flight status and browser-derived operational status have separate update paths.

### Base schedule

`build_base_week` creates seven calendar days starting from the supplied ISO date interpreted as UTC. It iterates routes and deterministic departure waves at 05:30, 07:15, 09:45, 12:00, 14:30, 17:00, 19:30, and 21:30, then adds small deterministic minute offsets.

Domestic daily frequency is multiplied by the requested traffic multiplier, which must be an integer from 1 through 8. International daily frequency is one. Estimated block duration is approximately `distance_km / 760 * 60 + 35` minutes, with a minimum of 55 minutes.

Airline selection cycles over synthetic entries for Air India, IndiGo, Vistara, Air India Express, and SpiceJet. A320 and B737 labels are attached to these synthetic schedules. Treat the catalogue as simulator configuration rather than a verified current airline timetable.

IDs are stable from day, route, and occurrence, such as `V6B-01-001-1`. After directed-route serialization, a greedy allocator selects a tail whose prior flight ended at least 45 minutes earlier or creates a new synthetic tail. The allocator checks temporal availability. Aircraft location continuity and airline/type ownership require additional modelling if those are relevant to a future task.

### Randomized scenario weeks

`build_seven_weeks` keeps the base schedule as scenario 1 and creates scenarios 2 through 7 with random seed `seed + week * 1009`. `randomize_week` clones base records, keeps base identity, and changes operational fields.

**Calendar behavior.** Cloning changes the week number and flight ID. The scheduled timestamps are inherited from the base week. These are seven scenario variants over the same base dates. A future feature that requires seven consecutive calendar weeks must add explicit timestamp offsets and update all dependent tests, signatures, and exports.

Randomization proceeds through regional disasters, airport/day congestion, daily weather and operational events, individual cancellations and delays, aircraft rotation recovery, and extra flights. Disaster types include cyclone, severe storm, and flooding. Weather types include thunderstorm, heavy rain, fog, high wind, and heat. Operational types include aircraft rotation, crew delay, ATC flow restriction, runway maintenance, and ground handling.

The generic delay draw assigns most probability to 5–35 minutes, followed by 36–90, 91–180, and rare larger delays up to the configured maximum. Weather, congestion, and operations can add their own delays. A noncancelled flight's actual departure equals scheduled departure plus delay, and actual arrival shifts with the same block duration. Tail rotation delays propagate through the scheduled tail order. Extra flights carry independent identities and flags.

The rerouted field is present, but this module currently preserves origin and destination and leaves explicit alternative path generation for additional work.

### Directed-route and tail capacity

`reserve_departure` finds conflicts on the same directed origin/destination pair and on a shared nonempty aircraft identity. It shifts actual departure and arrival to the next available slot, preserving block duration and recording added delay. Shared-tail reservations include turnaround padding. Reverse-direction routes are distinct.

`serialize_schedule` applies this in departure order and emits route-capacity delay events. The resulting assumption permits one scheduled airborne aircraft per directed route. This is a simplifying route reservation rule. Planned arrival reservations and physical destination-capture time can diverge once a flight runs late.

### Schedule validation

`validate_schedule` reports duplicate IDs, unknown airport or route references, identical endpoints, invalid time ordering, unsupported schedule status, negative delays, disagreement between actual departure and scheduled-plus-delay, route overlap, and aircraft turnaround conflicts. Hourly airport departure and arrival loads above configured capacity generate warnings.

The returned `ValidationReport` contains `ok`, errors, warnings, and statistics. The report is a structural and scheduling check. It does not establish aerodynamic feasibility, geographical route realism, weather response, or predictive accuracy.

`export_simulation` can write per-scenario flight-instance CSV files, event JSON files, and `validation_summary.json`. It is an explicit helper. The main live path provisions the backend, while the main batch path writes its own per-flight artifacts.

## Main runner and notebook loading

### Entry and configuration

The main executable is `notebooks/v6_simulation/run_v6.py`. The CLI accepts week 1–7, base start date, seed, traffic multiplier, optional flight limit, run prefix, maximum trajectory steps, TabPFN interval, explicit V5 notebook path, backend URL, RabbitMQ URL, realtime tick count, and wall tick interval.

`find_v5_notebook` checks an explicit path, then known V5 notebook names, then matching V5 files. The current available active file is `trajectory_generation_v5_realtime_live.ipynb`. Review selection order if multiple alternative notebooks are added.

`load_v5_generator` reads notebook cells through nbformat and executes source in a shared namespace. Batch loading stops after the complete multi-model generator is defined. Live loading continues through the realtime state definitions, skips named multi-model demonstration and validation cells, and exposes the notebook's realtime functions.

Earlier single-model demonstration cells occur before the multi-model section and can execute during loading. Notebook order and marker text therefore affect service startup. Keep function names and loader boundaries in sync when editing or replacing the notebook.

The live namespace needs the model features, fitted specialist dictionaries, feature builder, `RealTimeFlightState`, `realtime_update_flight`, and other helpers. Missing required symbols produce explicit startup errors.

### Run identity

`--run-prefix AUTO` creates a prefix based on a UUID. Prefixes are limited to 1–12 letters, digits, underscores, or hyphens. The runner prefixes flight and base IDs and rejects IDs above the backend's 50-character bound. Events with flight IDs receive corresponding prefixes.

This distinguishes intentionally new runs and allows the frontend and history endpoints to filter a run. When a valid checkpoint is present, its saved prefix takes precedence for continuation.

### Batch path

Omitting `--realtime-ticks` selects batch trajectory generation. The runner filters cancelled flights, optionally selects a flight limit in departure order, loads the models, constructs each seed, resolves the destination, and invokes `generate_complete_flight_v5_multimodel` sequentially.

Outputs under `notebooks/v6_simulation/outputs/v6_week_XX/` include `<flight_id>_seed.csv`, `<flight_id>_trajectory.csv`, and `run_summary.json`. The summary records attempted, successful, and failed generations, elapsed times, output names, point counts, and destination-capture flags. The success count uses a nonempty trajectory result, so inspect `reached_destination` separately. Per-flight exceptions are collected into the summary.

### Scheduled realtime path

Supplying `--realtime-ticks` selects the live scheduled engine. A value of zero means a continuous loop. A positive value bounds the number of world ticks.

1. Build the scenario world and select flights.
2. Load the V5 notebook and shared models.
3. Construct seed histories and a `RealTimeFlightState` per active flight.
4. Use V6 catalogue coordinates for live destination initialization.
5. Initialize and stagger specialist caches.
6. Build `ScheduledRealtimeEngine` and `V5RealtimePredictor`.
7. Restore a compatible checkpoint if configured and present.
8. Wait for the backend and provision reference data and flights.
9. Open the durable state publisher and run-specific control agent.
10. Emit snapshots, periodically save checkpoints, publish observations, and sleep for any remainder of the wall tick budget.

The complete flight catalogue can include cancelled services, while the initial model-driven state set excludes them. Extra flights use a null backend base-flight reference when a referenced parent record does not exist.

## World clock and recursive histories

`ScheduledRealtimeEngine` is the active world scheduler. It advances a single clock by 10 simulated seconds per step. The default wall interval is one second, yielding a target speed of 10 simulated seconds per real second. Work that exceeds one second reduces achieved simulation speed. The program sleeps only for a positive remaining budget.

Each flight waits until actual departure. During the initial 290-second seed interval, the engine emits the seed observation matching the world timestamp. After seed exhaustion it calls the V5 predictor once per step. The predictor must return the state at the next fixed timestamp. Missing seed timestamps or an out-of-sync model state raise errors.

The generic `RecursiveFlightState` stores the latest 30 rows and interprets predictor DataFrames. It includes timestamp-bracketing extraction and interpolation for generic callers. The active V5 realtime adapter requires its fixed output `dt_sec` to match the world step and supplies the exact next observation. Generic module defaults and older demonstrations use five seconds, while this Compose path explicitly uses ten.

`V5RealtimePredictor` identifies the per-flight notebook state using `trajectory_id`, invokes the notebook update function, validates the timestep, and wraps its single output row as a DataFrame. `FlightCompleted` is caught by the scheduled engine and adds the flight to its internal completed set.

A flight that has passed its planned arrival stays airborne and is labelled delayed in the snapshot until physical destination capture. Completion stops its emissions. The state-event payload carries telemetry and phase, without a corresponding authoritative arrived-status update to the `flights` record in this path. Browser status is derived from flight metadata, snapshot age, and schedule, so lifecycle completion should be reviewed before implementing arrival analytics.

The live path emits one next-state observation per active flight and tick. The alternative buffered FastAPI API supports a different prediction-buffer contract. Read the active entry point when deciding which forecasting capability exists in the browser application.

## Publishing and database flow

### HTTP catalogue provisioning

`BackendPublisher` owns a requests session, checks `/health`, and ensures airports, airlines, directed routes, and flights exist through the API. It caches resolved identifiers in memory. Provisioning runs before state events are sent, because the consumer rejects a state event for a flight absent from the database.

The helper also supports direct HTTP state publishing when RabbitMQ is intentionally omitted. The Compose path uses the RabbitMQ publisher. Direct HTTP writes should be reviewed separately for any requirement involving historical persistence or realtime broadcasts, since the queued consumer has the explicit transactional history-and-inbox behavior.

### Durable state events

`RabbitMQPublisher` creates a topic exchange and durable queues, enables publisher confirms, sends persistent messages with mandatory routing, retries connection/publish failures up to its configured retry count, and reconnects after errors.

| Item | Name |
|---|---|
| Exchange | `flight.events` |
| State routing key and event type | `flight.state.updated` |
| Persistence queue | `flight.state.persist` |
| Dead-letter exchange | `flight.events.dlx` |
| Dead-letter queue | `flight.state.dead` |
| Schema version | 1 |

The envelope contains `eventId`, `eventType`, `schemaVersion`, `publishedAtUtc`, and `data`. Data uses camelCase keys such as `flightId`, `timestampUtc`, `latitude`, `longitude`, `altitudeFt`, `groundSpeedKt`, `verticalRateFpm`, `trackDeg`, `accelerationKtPerSec`, `turnRateDegPerSec`, and `phase`.

Event identity is UUID5 derived from flight ID and state timestamp. Replaying a particular flight/timestamp therefore produces the same event ID. One snapshot becomes one event per included aircraft.

### Consumer transaction and SignalR

`RabbitMqFlightStateConsumer` is an ASP.NET hosted background service. It consumes with manual acknowledgements and prefetch one. It validates the envelope, confirms the flight exists, checks the inbox, updates the latest state when the timestamp is current or newer, and inserts the historical point if the flight/timestamp pair is absent.

The state, history point, and inbox record are saved together through EF Core. The RabbitMQ acknowledgement follows successful persistence. Invalid messages are rejected into the dead-letter path. Transient persistence failures are negatively acknowledged for requeue.

After commit, the consumer broadcasts an eligible latest-state update. A failed broadcast is logged after persistence, and clients recover through REST snapshots on reconnect. A repeated inbox event is deduplicated. This implements at-least-once delivery with idempotent persistence, with browser delivery handled separately.

## Checkpoints and recovery

### Stored state

`FLIGHT_CHECKPOINT_PATH` configures checkpoint persistence. Compose sets `/app/state/checkpoint.pkl` on a named volume. A checkpoint captures the scenario signature, run prefix and ID, world time and tick, flight catalogue, completed set, each outer history, the last 30 V5 feature rows, model-step counters, reached flags, TabPFN caches, last outputs, pending snapshot data, and Python/NumPy/Torch/CUDA random state.

It captures inference context and simulation state. Model loading and specialist fitting still occur before restoration in the current runner.

`save_atomic` writes a temporary file in the destination directory, flushes and fsyncs it, and replaces the target path. This protects the file replacement operation against partial writes. Only trusted worker-created checkpoint files should be loaded because the format uses pickle.

### Frequency and startup behavior

The worker saves an initial checkpoint and periodically captures one every 60 live ticks by default. At ten seconds per tick that is ten simulated minutes. `FLIGHT_CHECKPOINT_INTERVAL_TICKS` can change the interval. Control operations can request an immediate checkpoint through the callback.

`FLIGHT_CHECKPOINT_REQUIRED=1` causes startup to fail if the expected checkpoint is missing. The default is zero. Existing checkpoints are still loaded when present. The signature contains scenario settings such as week, start date, seed, traffic multiplier, flight limit, explicit notebook selection, and refresh interval. Compatibility comparison currently removes the TabPFN interval from both signatures.

On restore, the runner reloads states and RNGs, reapplies refresh staggering, asks the API to trim observations beyond the checkpoint time, and can republish the pending snapshot using deterministic event identities.

**Recovery scope to understand before modifying this code.** The current `recovery/trim-after` endpoint selects and trims telemetry by timestamp across the history tables without a run-prefix filter. Inbox identities and broker messages have separate lifecycles. Any work on recovery correctness should inspect the interaction between trimming, previously deduplicated messages, pending queue deliveries, and replay. The implemented sequence should be evaluated against the requested failure scenario before promising exact restoration across all services.

### Bootstrap migration

`bootstrap_checkpoint.py` and `bootstrap_recovery.build_snapshot` can construct an initial checkpoint from a pre-checkpoint database export. They require consistent active timestamps and contiguous 30-point windows where prediction has begun. Database-rounded telemetry is used and TabPFN caches are regenerated, so the migration is approximate. The script refuses to overwrite an existing checkpoint and embeds a hard-coded scenario signature that must match the intended exported run.

## Live control commands

The frontend sends a command to `/api/simulation-control/commands`. The API records command status in PostgreSQL and publishes it with confirmation to `simulation.commands.<run-id-without-hyphens>`. The worker polls commands at tick boundaries and maintains a heartbeat and lease. API online status uses a three-minute heartbeat age threshold.

| Command kind | Operation |
|---|---|
| `add_flight` | Add a synthetic service with supported endpoints, airline, flight number, and departure offset |
| `delay_flight` | Delay an eligible future flight and rebuild its aligned seed/state |
| `cancel_flight` | Cancel an eligible future flight |
| `airport_weather` | Apply a validated weather-related departure delay to future services in the selected window |

New-flight departures must be 1–720 simulated minutes from now. Flight delay values are 1–240 minutes where applicable. International flight commands require an Indian endpoint. Identical or unsupported endpoints, invalid airline/flight-number values, unsupported weather values, and changes to already airborne flights are rejected by the command logic.

`add_flight` derives the identity from the command UUID, constructs state before provisioning, reserves route capacity, writes catalogue data, then inserts it into the in-memory engine and predictor. Re-delivery can identify an already-added flight.

Schedule-changing commands prepare new flight records and seeds, call the backend's transactional apply-changes endpoint, then replace memory state. The worker can query previously applied changes to reconstruct memory following a failure after a database commit. Command status progresses through publishing, queued, processing, applied, rejected, abandoned, or recovery-related handling according to the code path.

The API exposes worker registration, status, command listing/submission/claim/result/application endpoints, weekly-event storage, and airport-weather queries. A command with uncertain broker delivery includes its ID and should be inspected before a user retries it, because a retry can represent a new command.

## Backend architecture

The API project is `FlightIntelligenceBackend/FlightIntelligenceBackend/FlightIntelligenceBackend.csproj`. It targets `net10.0` and references ASP.NET OpenAPI 10.0.11, Npgsql EF Core 10.0.3, RabbitMQ.Client 6.8.1, and Swashbuckle 10.3.0.

### Startup and configuration

`Program.cs` loads configuration, checks the database connection string, registers the EF context and resource services, adds SignalR, configures local CORS, and conditionally registers the RabbitMQ consumer if `RabbitMq:Uri` is present.

The connection key is `ConnectionStrings:FlightIntelligenceDb`, supplied in Compose as `ConnectionStrings__FlightIntelligenceDb`. The broker key is `RabbitMq:Uri`, supplied as `RabbitMq__Uri`.

For local development, a helper searches the application directory and parent directories for `.env`, translates double underscores in keys to configuration separators, and appends the values as in-memory configuration. Those appended keys can override earlier providers. Check this when a local backend process unexpectedly uses different connection settings from its shell environment.

Startup calls `Database.EnsureCreatedAsync()` and executes additive SQL for control tables and the queue inbox. A conventional EF migration history is absent from this setup. Schema changes for existing volumes need an intentional migration or additive update path because `EnsureCreated` does not migrate existing tables.

Development mode enables Swagger at `/swagger`, Swagger JSON at `/swagger/v1/swagger.json`, and the OpenAPI mapping. `/` redirects to Swagger. `/health` returns an ok status and a new backend-process run ID. That ID differs from the simulation control run ID.

CORS currently allows `http://localhost:3000` and `http://localhost:5173` with headers, methods, and credentials. The API maps `/hubs/flight-states`. The current startup configuration is for local development, with application routes and controls exposed through the localhost-bound Compose ports.

### Layers

| Directory | Role |
|---|---|
| `Controllers/` | Routing, request handling, response status codes, and specialized control/history operations |
| `Dtos/` | Create, update, response, and pagination contracts |
| `Services/` | Resource lookup, mapping, validation, and persistence operations |
| `Models/` | EF entities |
| `Data/` | `FlightIntelligenceDbContext` and seeding support |
| `Messaging/` | Queue envelope and transactional state consumer |
| `Realtime/` | SignalR groups and publication after persistence |

`DbSeeder.cs` and `scripts/seed_dev_data.sql` provide additional development-seeding code. The active simulation provisions its own reference data and flight catalogue over HTTP. Review the seeding helpers before running them against a populated database.

### Database tables and identity

| Table | Main purpose |
|---|---|
| `airports` | Airport identities, coordinates, country, timezone, and elevation |
| `airlines` | Airline identities and codes |
| `aircraft` | Registration/model and optional airline association |
| `routes` | Unique directed airport pair and route distance |
| `flight_schedules` | Recurring or scheduled service metadata |
| `flights` | Flight instance, endpoints, scheduled/actual times, status, delay, extra/reroute flags |
| `flight_states` | Latest stored state keyed by flight ID |
| `flight_trajectory_points` | Historical state points with unique flight ID and timestamp |
| `flight_events` | Operational events and JSON metadata |
| `weather_events` | Separate weather-resource records with location, severity, and time bounds |
| `queue_inbox_messages` | Consumed event identities for deduplication |
| `simulation_control_worker` | Current singleton worker lease and clock |
| `simulation_control_runs` | Registered simulation run identities |
| `simulation_control_commands` | Command payloads, processing state, results, and audit times |
| `simulation_weekly_events` | Run-specific randomized event catalogue |

EF mappings define primary keys, unique airport and airline codes, unique aircraft registration, unique directed routes, state/history relationships, and resource indexes. Deletion behavior varies by relationship. State and trajectory records follow their parent flight through configured cascades, while some catalogue references restrict deletion or become null.

Coordinates are stored with decimal precision 9,6. Altitude, speed, and vertical rate use 10,2. Track uses 7,3, and acceleration and turn rate use 10,5. This rounding matters when reconstructing a model window from database telemetry.

### Browser-facing API surface

Resource collections generally use `page`, `pageSize`, and a response with `items`, `totalCount`, `page`, `pageSize`, and `totalPages`. Refer to each controller or Swagger for exact bounds and create/update fields.

| Route family | Relevant behavior |
|---|---|
| `/api/airports` | CRUD and `by-icao/{icaoCode}` |
| `/api/airlines` | CRUD |
| `/api/aircraft` | CRUD and `by-registration/{registration}` |
| `/api/routes` | CRUD and directed-route `find` |
| `/api/flight-schedules` | CRUD |
| `/api/flights` | CRUD, run-prefix filtering, status, departing, and arriving queries |
| `/api/flight-states` | Latest states, run-prefix filtering, and per-flight access |
| `/api/flight-trajectory-points` | History CRUD, per-flight points, and specialized history/recovery endpoints |
| `/api/flight-events` | CRUD and flight-specific events |
| `/api/weather-events` | CRUD and weather-resource access |
| `/api/simulation-control` | Lease, run clock, commands, weekly events, and airport-weather summaries |

Important history endpoints are listed below.

| Method and path below `/api/flight-trajectory-points` | Behavior |
|---|---|
| `GET history/runs` | Saved prefixes and first/last observation times inferred from stored telemetry |
| `GET history/range?runPrefix=...` | First and last stored times for a run |
| `GET history/snapshot?at=...&runPrefix=...` | Latest recorded point per flight within a 20-second lookback |
| `GET flight/{flightId}/covered-path` | Ordered recorded coordinates, altitude, speed, and vertical rate |
| `GET flight/{flightId}/recovery-window?at=...` | Up to 30 latest stored rows ending at or before the requested time |
| `POST recovery/trim-after?at=...` | Rewind latest states and remove history beyond the supplied checkpoint cutoff |

Historical snapshots cap the result at 2,000 flights and return HTTP 413 above that cap. The covered-path endpoint returns the entire selected stored path without explicit paging. Large histories therefore have a separate scalability consideration from paginated catalogue endpoints.

### SignalR contract

The hub exposes `SubscribeToDashboard`, `UnsubscribeFromDashboard`, `SubscribeToFlight`, and `UnsubscribeFromFlight`. Dashboard clients join `flight-dashboard`; flight detail clients join `flight:<flight-id>`. The event name is `flightStateUpdated` with the camelCase state payload described in the queue section.

The browser subscribes to a dashboard group or a single-flight group. Catalogue snapshots, history, and reconnection recovery use REST.

## Frontend architecture

The frontend is a React and TypeScript Vite application. Its dependencies include Leaflet/react-leaflet, Microsoft SignalR, Framer Motion, Tailwind utilities, icon packages, and Geist fonts. `package-lock.json` determines the installed dependency resolution. Package manifest ranges can differ from the exact installed version.

### Entry points and visible features

`main.tsx` starts the application. `App.tsx` routes paths matching `/flights/{flightId}` to `FlightDetailPage`; other paths render `LiveMap`. The current root interface is the full-screen map with a collapsible flight sidebar, filtering, airport selection, a selected-flight inspector, live controls, history selection, and local/simulation clocks.

`FlightTable`, `FlightCard`, and related components remain in the source tree. Follow current imports from `App.tsx` before assuming every component has a separate active page.

| Frontend file | Responsibility |
|---|---|
| `App.tsx` | Main map, run scoping, selected flight, control/history panels, clocks |
| `hooks/useFlightData.ts` | REST loading, normalized state store, SignalR lifecycle, batching, retries |
| `api.ts` | API base URL, timeouts, pagination, catalogue/state/history calls |
| `realtime.ts` | Connection construction, subscriptions, reconnection behavior |
| `types.ts` | Frontend flight, state, airport, view, and page contracts |
| `domain.ts` | State validity, timestamp ordering, status derivation, filters, motion categories |
| `FlightMap.tsx` | Leaflet map, markers, airports, sidebar, selection, trail collection |
| `AircraftMarker.tsx` | Marker icon, display animation, selection handling |
| `aircraftMotion.ts` | Stateful display velocity and correction controller |
| `motionDisplay.ts` | Additional interpolation and bounded estimate helpers |
| `SpeedTrail.tsx` | Speed-colored recorded path |
| `SolarTiles.tsx` | Solar-time/day-night map presentation |
| `FlightInspector.tsx` | Selected-flight operational and telemetry information |
| `AirportSchedule.tsx` | Airport-associated flight schedules |
| `SimulationControlPanel.tsx` | Command forms, worker status, command results, weekly events |
| `HistoryPanel.tsx` | Saved run/time selection and loading recorded snapshots |
| `FlightDetailPage.tsx`, `HistoryChart.tsx` | REST-backed detail and recorded telemetry plots |
| `JourneyProgress.tsx`, `formatters.ts` | Planned-time progress and presentation formatting |
| `styles.css` | Application visual styling |

### Snapshot and update flow

`API_BASE_URL` uses `import.meta.env.VITE_API_BASE_URL`, falling back to `http://localhost:8080`. General GET calls have a 15-second timeout. Catalogue loading requests pages of 100 and fetches subsequent pages in batches of up to four concurrent requests.

`useFlightData` loads the roster, current states, and airports. For the map, it attempts to obtain the active flight prefix from simulation-control status. For a detail page it scopes the request and SignalR subscription to one flight.

Incoming SignalR states are queued and merged every 100 milliseconds. `validState` checks identity, timestamp, finite coordinates, and geographic bounds. `mergeStates` rejects a state whose timestamp is older than or equal to the stored timestamp. Unknown incoming flight IDs trigger a catalogue reload.

The connection uses automatic reconnect delays of 0, 2, 5, and 10 seconds. After reconnecting, it resubscribes and reloads REST state. Initial connection failure schedules a retry after five seconds. Cleanup stops the connection, flush timer, and retry timer.

`App.tsx` refreshes the active worker prefix every ten seconds. The map uses the maximum available state timestamp as simulation time. A prefix change clears selection and history mode. The application displays a delayed-observation indicator after 30 real seconds without a received update when an update has previously arrived, or when a data error is present.

### Status and filtering

The domain logic derives displayed status from stored status, actual/scheduled times, presence of a state, and state age relative to simulation time. Observations over 60 simulated seconds behind the current world snapshot are stale for the active list. Late aircraft with recent state are included when the default Active filter is selected.

Motion is derived from vertical rate. Above +300 fpm is climbing, below -300 fpm is descending, and descending below 3,000 ft can be displayed as landing. Other finite rates are level. The model's distance-based phase remains a separate field.

Filters support search, airline, endpoint airports, domestic/international groups, Indian geographic regions, selected airport lists, and status. Model phase exists in filter state, while the current `matchesFilters` implementation should be checked before assuming that every stored filter field is enforced.

### Display estimates and recorded trails

The active marker imports `AircraftMotion`. It estimates a display velocity from speed, track, and the observed simulation-to-wall-time ratio. It gradually corrects the display toward incoming observations, handles longitude wrapping, and avoids snapping or reversing when an observation arrives behind the displayed estimate. It bounds accumulated animation work after a suspended browser tab.

Marker animation is enabled for connected live viewing and disabled for historical mode, terminal/cancelled flight statuses, and reduced-motion preferences. The active `AircraftMotion` controller and the helpers in `motionDisplay.ts` have different implementations. The eight-simulated-second helper bound in `motionDisplay.ts` should not be attributed to the active controller without checking the import path.

The displayed estimate is separate from the normalized flight-state store. Telemetry history is obtained through the covered-path API and merged by timestamp. A selected path refreshes approximately every 15 seconds. Historical viewing clips the trail at the selected time. Display animation estimates are not written to PostgreSQL or used as model feedback by this frontend.

### History

`HistoryPanel` lists saved periods, obtains their recorded time ranges, and requests a snapshot at the chosen time. It then loads corresponding flight records in groups of up to eight requests. The map uses those records and snapshot states, fixes the selected time, and disables live marker motion. Return to live restores the current run view.

This is a recorded snapshot viewer. The source also contains helper and presentation code for other history interactions, but automatic full-flight playback should be assessed from the active UI before promising it.

## Docker implementation

### Compose services

| Service | Image or build | Host access | Persistence and dependencies |
|---|---|---|---|
| `database` | `postgres:16-alpine` | Internal port 5432 | `postgres_data` volume, readiness via pg_isready |
| `rabbitmq` | `rabbitmq:3.13-management-alpine` | Management at `127.0.0.1:15672` | Broker readiness via diagnostics; no explicit broker data volume |
| `api` | Backend Dockerfile | `127.0.0.1:8080` | Waits for healthy database and RabbitMQ |
| `frontend` | Frontend Dockerfile | `127.0.0.1:5173` to container port 80 | Starts after API service start |
| `simulation` | Python/CUDA worker Dockerfile | Publishes internally | Requires GPU, API start, healthy RabbitMQ, data/model/code mounts, checkpoint volume |

Named volumes are `postgres_data` and `simulation_state`, qualified with the Compose project name by Docker. RabbitMQ queues and messages are durable within its storage, while the current Compose configuration does not preserve that storage in an explicitly named data volume when the broker container is replaced. Evaluate that distinction when implementing cross-service recovery or changing the broker container lifecycle.

### Worker image and mounts

The worker image starts from `python:3.12-slim`. It installs `torch==2.11.0+cu128` from the CUDA 12.8 PyTorch index, followed by `requirements.worker.txt`. It sets unbuffered output, disables bytecode writing and pip cache, sets `/app` as the project root, and sets the Python module search path to the V6 directory.

The pinned direct dependencies include requests 2.34.2, pandas 3.0.5, pyarrow 25.0.1, airportsdata 20260803, nbformat 5.11.1, scikit-learn 1.9.0, tabpfn 8.4.0, and pika 1.3.2. python-dotenv is imported directly by notebook code and was installed transitively in the verified worker build. A fresh local environment using only the smaller `requirements.txt` lacks the full ML/runtime dependency set.

The image copies the active V5 notebook and V6 worker code. Its entrypoint is Python running `/app/notebooks/v6_simulation/run_v6.py`. The default Dockerfile CMD is overridden by Compose.

| Host source | Container target | Mode |
|---|---|---|
| `./data` | `/app/data` | Read-only |
| `./models` | `/app/models` | Read-only |
| `./notebooks/v6_simulation` | `/app/notebooks/v6_simulation` | Read-only |
| Named `simulation_state` volume | `/app/state` | Persistent read/write |

V6 Python edits are visible through the code mount and take effect after restarting the worker. The active V5 notebook is copied into the image outside that mounted V6 directory, so notebook edits require rebuilding the simulation image. Changes to Python dependencies also require rebuilding. The large CUDA layer can be reused when its build instruction and earlier inputs remain cached.

Compose requests GPU access with `gpus: all`, then selects visible CUDA device zero. This configuration depends on working Docker Desktop Linux GPU support and a compatible host driver.

### Current simulation command

```text
--week 2
--start-date 2026-12-07
--traffic-multiplier 4
--run-prefix AUTO
--tabpfn-interval 1200
--realtime-ticks 0
```

This selects scenario variant 2 over the base dates beginning 7 December 2026. The model seed defaults to 42. The run is continuous and targets ten simulated seconds per one real-second loop. A valid saved checkpoint resumes its own prior prefix and state according to the compatibility rules.

The run observed on 20 November had 4,320 scheduled flights, 144 cancellations, and 4,176 initial active model states. These counts describe that configuration and code snapshot.

### Backend and frontend images

The backend uses a multi-stage build with the .NET 10 SDK for restore and publish, then a .NET 10 ASP.NET runtime image. It listens on container port 8080. Database and broker settings are supplied through Compose environment variables.

The frontend builds with Node 22 Alpine, runs `npm ci` using the lockfile, copies frontend source, and runs the TypeScript/Vite production build. Nginx 1.28 Alpine serves the resulting assets on container port 80. `nginx.conf` falls back to `index.html` for client-side routes such as `/flights/...`.

The current Nginx configuration serves static frontend assets. Browser API requests use the Vite base URL and reach the API's separately exposed port. `VITE_API_BASE_URL` is a build-time setting. Passing a new runtime environment variable to the Nginx container alone does not rewrite the compiled frontend bundle. A remote deployment needs a deliberate frontend build configuration and matching API CORS settings.

### Configuration inventory

| Variable | Role |
|---|---|
| `TABPFN_TOKEN` | Required TabPFN runtime access token |
| `POSTGRES_PASSWORD` | PostgreSQL credential used by database and API connection string |
| `RABBITMQ_PASSWORD` | Broker credential used by broker, API, and worker |
| `ConnectionStrings__FlightIntelligenceDb` | Backend database connection |
| `RabbitMq__Uri` | Backend AMQP URI |
| `BACKEND_URL` | Worker HTTP backend target |
| `RABBITMQ_URL` | Worker AMQP target |
| `FLIGHT_INTELLIGENCE_ROOT` | Notebook project root |
| `CUDA_VISIBLE_DEVICES` | Worker-visible CUDA device selection |
| `FLIGHT_CHECKPOINT_PATH` | Worker checkpoint file |
| `FLIGHT_CHECKPOINT_REQUIRED` | Fail startup when an expected checkpoint is absent |
| `FLIGHT_CHECKPOINT_INTERVAL_TICKS` | Periodic save cadence, default 60 in the runner |
| `VITE_API_BASE_URL` | Frontend API base baked at build time |

`.dockerignore` excludes `.env`, nested `.env` variants, node_modules, frontend dist, virtual environments, bytecode, build outputs, data, models, and V6 output artifacts. Required data and models reach the worker through mounts.

## Startup and operation runbook

Run the commands in this section from the repository root unless a command changes directories. For a first installation, follow the [setup guide](README.md).

### Before startup

1. Start a Linux Docker engine with NVIDIA GPU support.
2. Confirm the checkout includes the three Parquet splits, the saved GRU checkpoint, the active notebook, and the V6 source directory.
3. Confirm the project's `.env` supplies `TABPFN_TOKEN` and the intended optional database/broker password overrides. Use the root configuration template for a new installation.
4. Check `docker compose ps -a` and the worker logs for an existing run or checkpoint before deciding whether to continue it or create a new scenario.
5. Use the existing persistent volumes when continuing a run. A deliberate new scenario requires a distinct checkpoint destination or a controlled checkpoint transition as well as a new run prefix.

### Build and start all services

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail 80 simulation
```

The API and frontend can become available before simulation startup finishes. The worker scans training data for normalization, executes notebook setup, fits specialists, initializes flight states, provisions the flight catalogue, and then starts live publishing. Allow for substantial cold-build and startup time.

The CUDA image built on 20 November had an inspected size of approximately 12.0 GB, with a compressed listing near 4.23 GB before unpacking completed. Downloading CUDA dependencies, exporting layers, and unpacking accounted for much of the startup preparation. The notebook setup/load itself took 51.56 seconds in the verified run. These observations depend on cache, network, disk, and hardware conditions.

### Local URLs

| Surface | URL |
|---|---|
| Main application | `http://localhost:5173` |
| API health | `http://localhost:8080/health` |
| Swagger | `http://localhost:8080/swagger` |
| RabbitMQ management | `http://localhost:15672` |

The browser uses `localhost` for API requests. Opening the frontend from another machine requires adapting the frontend API target and API origin configuration.

### Verify the running path

```powershell
Invoke-RestMethod http://localhost:8080/health
Invoke-RestMethod 'http://localhost:8080/api/simulation-control/status'
Invoke-RestMethod 'http://localhost:8080/api/flights?page=1&pageSize=1'
Invoke-RestMethod 'http://localhost:8080/api/flight-states?page=1&pageSize=1'
docker compose logs --tail 40 simulation
docker compose logs --tail 40 api
```

A healthy startup eventually reports model setup, backend readiness, catalogue provisioning, a ready RabbitMQ publisher, simulation controls, and periodic tick summaries. A catalogue with no live states can indicate that initialization or provisioning is still underway. Check the worker stage before treating an empty map as a frontend defect.

Use a real flight ID from the state response to inspect `/api/flight-trajectory-points/flight/{flightId}/covered-path`. That verifies historical persistence in addition to latest-state delivery. Check the visible simulation clock and receipt timing when assessing live progress.

### Rebuild and restart scope

```powershell
# Frontend source or static serving configuration changed
docker compose up -d --build frontend

# Backend source changed
docker compose up -d --build api

# V6 Python source changed under the mounted code directory
docker compose restart simulation

# Active V5 notebook or Python dependencies changed
docker compose build simulation
docker compose up -d simulation
```

A worker restart still performs model initialization before restoring a configured checkpoint. If a code change makes stored state incompatible, update the compatibility contract and decide explicitly how the intended run should be continued.

### Stop and resume

```powershell
docker compose stop
docker compose start
```

A normal stop preserves the containers and named volumes. The simulation has `restart: on-failure`, which restarts a failing process but respects an intentional stop. PostgreSQL history and worker checkpoint persistence depend on their named volumes. Broker persistence depends on its container storage in this Compose configuration.

Any operation that removes volumes or replaces an existing checkpoint changes the retained run state. Use a separate volume for an independent run.

### Run a small local batch

The local environment must have the worker's ML packages, compatible PyTorch, a TabPFN token, the model checkpoint, and data files.

```powershell
.\.venv\Scripts\python.exe notebooks\v6_simulation\run_v6.py --week 2 --start-date 2026-12-07 --flights 2 --max-steps 3000 --tabpfn-interval 75
```

This invokes the batch branch and writes CSV/JSON output files under the V6 output directory. It can also update the normalization artifact when the local model directory is writable. A Compose `run` batch inherits the read-only mounted V6 code directory, including the default output location, so provide an explicitly writable output arrangement before using that variant.

### Frontend development outside Docker

```powershell
Set-Location frontend
npm ci
npm run dev
```

Vite uses port 5173 with `strictPort=true`. Stop the Docker frontend if it already owns that port. A local `.env.local` can supply `VITE_API_BASE_URL`. The API must run at that target and permit the browser origin.

For local backend development, configure the connection string and broker URI, then run the .NET project through the installed SDK. Its local launch profile may select a different port from the Docker port, so check `Properties/launchSettings.json` and actual startup output. `scripts/test_api_suite.py` contains a historical hard-coded backend URL on port 5157 and performs API operations. Review its actions and target before using it against a retained run.

## Tests and reproducible audit

### Simulation tests

```powershell
Set-Location notebooks/v6_simulation
..\..\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The working directory matters for imports. Running discovery from an unrelated root without arranging the V6 module path can cause module-import errors.

The tests cover airport coordinate and route consistency, the optional API contract, realtime stepping, scheduler determinism, scenario identity, population, extras, international routes, route/tail reservations, late-flight retention, control changes, and V5 adapter behavior.

The optional FastAPI modules and related tests have dependencies beyond the main worker's direct requirements list. The messaging control module requires pika, which is explicitly pinned in `requirements.worker.txt`.

### Frontend checks

```powershell
Set-Location frontend
npm run build
npm test -- --maxWorkers=2
```

On 20 November, production compilation and Docker frontend build succeeded. The frontend test run completed 48 passing tests and two failures in airport filter accessibility and journey arrival-status wording. Some old expectations diverge from the current UI behavior. Inspect the components and test intent before changing either side.

### ML architecture audit

```powershell
.\.venv\Scripts\python.exe scripts\audit_ml_architecture.py
```

This audit reads the notebook's pure guidance functions, checks sensitivity to proposed predictions, evaluates a deterministic seed's numerical relations, and scans split identifiers, intervals, and source labels. It does not fit the specialist models or provide a predictive-accuracy benchmark.

The [ML audit results](docs/ml-audit-results-2026-11-20.json) contain the recorded measurements.

## Reference run

The following measurements are from a full five-service run on 20 November 2026 with the 10,000-trajectory research dataset.

| Check on 20 November | Observed result |
|---|---|
| All five Compose services | Running |
| PostgreSQL and RabbitMQ checks | Healthy |
| API `/health` | ok |
| Frontend HTTP response | 200 |
| Notebook runtime | CUDA selected on RTX 4050, GRU loaded, HGB and TabPFN fitted |
| Notebook setup/load | 51.56 seconds |
| Scenario catalogue | 4,320 flights, including 144 cancellations |
| Live tick sample | Tick 60, 15 active aircraft |
| Stored path sample | 49 observations for a sampled flight |
| Browser | Moving aircraft, connected state, advancing simulation clock |
| Simulation suite | 39 tests passed |
| Frontend suite | 48 tests passed, two failed |

## Existing audit and research documents

- [ML and research and hosting review](docs/research-and-hosting-review-2026-11-20.md) contains detailed findings, related papers, proposed model-removal experiments, publication routes, SageMaker feasibility, and cost assumptions.
- [ML audit results](docs/ml-audit-results-2026-11-20.json) records split counts, source type, intervals, seed consistency, and guidance sensitivity.
- [AWS price evidence](docs/aws-price-check-2026-11-20.json) contains the public price-list extract checked on 20 November.
- [Browser evidence](docs/running-app-2026-11-20.jpg) shows the verified live map.
- [Airport and stored-history audit](docs/data-audit-2026-11-07.md) records corrected airport codes and historical data limitations. Its 30-airport scope predates the current 57-airport catalogue.
- [Data pipeline](docs/DATA_PIPELINE.md), [dataset notes](docs/DATASET.md), [synthetic generator notes](docs/SYNTHETIC_TRAJECTORIES.md), and [trajectory schema](docs/TRAJECTORY_SCHEMA.md) document earlier pipeline stages and conventions. Resolve discrepancies against current paths and measured files.

## Known limitations

Updated 21 November 2026.

| Priority or area | Current issue | Relevant code or evidence |
|---|---|---|
| Scientific evidence | Predictive benefit of the learned residuals over guidance alone has not been measured on held-out data | `test_ml_guidance.py`, audit script |
| Live throughput | One TabPFN refresh takes about 19 s on an RTX 4050 laptop GPU, so Compose keeps a 1200-tick interval. Batching due flights into one `predict` call per tick is the recommended fix | `multimodel_controls`, `run_scheduled_realtime` |
| Training/inference alignment | Live windows are resampled to 20 s; the first 5 live minutes use front-padded windows, and batch mode mixes timesteps | `gru_input_window` |
| Checkpoints | Format version 2. Older or mismatched checkpoints are renamed to `*.incompatible-<UTC time>` and a new run starts, unless `FLIGHT_CHECKPOINT_REQUIRED=1` | `checkpoint.py`, `run_v6.py` |
| Calendar semantics | Fixed: scenario week N starts `7 * (N-1)` days after the base start date. The Compose week-2 run therefore starts on 14 December 2026 | `randomizer._clone` |
| Lifecycle status | Fixed: physical capture calls `POST /api/flights/{id}/arrival` (status `ARRIVED`, actual arrival time). Arrivals still queued when the worker crashes are not replayed after restore | Scheduled engine, `run_v6.py` |
| Recovery | `trim-after` now requires `runPrefix` and trims only that run. Inbox and broker interactions with replay are unchanged | Recovery endpoint |
| Broker lifecycle | Fixed: `rabbitmq_data` volume and a fixed broker hostname | Compose |
| Operational realism | One airborne flight per directed route, tails assigned by time availability only, generic dynamics, and no generated reroute paths | Scheduler, route capacity, guidance |
| Display fidelity | Marker animation estimates can differ from stored positions | Active `AircraftMotion` import path |
| Frontend | Fixed: airport group filter controls restored, and the model phase filter is now enforced. All 51 tests pass | `FlightFilters.tsx`, `domain.ts` |
