# Flight Intelligence model audit and deployment study

Evaluation date: 20 November 2026. The cloud cost examples use a hypothetical $160 compute budget and US East (N. Virginia) prices from that date.

The simulation can support a research project, but its current multi-model path needs a correction before a paper can attribute trajectory quality to GRU, HGB, or TabPFN. Direct experiments show that the guidance controller removes the effect of model predictions. A bounded SageMaker Processing job is a practical cloud target after the runtime is packaged for its input and output contract. Continuous GPU hosting would consume $160 in approximately 4.7 to 9.1 days of compute at the US East rates checked here.

## Code and data examined

The review covers the live V5 notebook, the separate V6 physics and TabPFN notebook, `v5_seed_builder.py`, `run_v6.py`, scheduling, randomization, validation, realtime adapters, route capacity, messaging, checkpoint recovery, synthetic data generation, model metadata, current Parquet splits, and Docker configuration.

The reproducible diagnostic is `scripts/audit_ml_architecture.py`. Its output is saved in `docs/ml-audit-results-2026-11-20.json`. Run it from the repository root with `python scripts/audit_ml_architecture.py`. It reads the current notebook definitions and split files without retraining models.

## Architecture traced through the live entry point

1. V6 builds a deterministic base schedule and derives randomized weeks containing delays, cancellations, disruptions, and additional flights.
2. The seed builder constructs 30 observations per flight at 10-second intervals using airport coordinates and integrated kinematics.
3. `run_v6.py` executes selected setup and function cells from `trajectory_generation_v5_realtime_live.ipynb` in a shared Python namespace. It loads the saved GRU and fits HGB and TabPFN specialists during startup.
4. The GRU consumes nine physical features over a 30-row history. HGB and TabPFN predict vertical rate, acceleration, and turn rate from 12 current-state and destination features. The configured blend weights are 0.50, 0.20, and 0.30 for GRU, HGB, and TabPFN respectively.
5. Guidance, constraint enforcement, and deterministic position integration produce the next state. The scheduled engine advances all active flights on one 10-second simulation clock.
6. RabbitMQ carries state observations to the .NET API, PostgreSQL stores history, and SignalR updates the React map. Local checkpoints retain the world clock, flight windows, caches, and random generator state.

## Independent findings

### Model predictions have no effect after guidance

**Critical.** In notebook cell 28, `predict_multimodel_next_state` writes blended predictions into control entries 4, 5, and 6. It then calls `apply_phase_guidance` from cell 13. That function recomputes altitude, speed, vertical rate, acceleration, turn rate, and heading exclusively from the previous state, destination, timestep, and deterministic profile. `advance_position` then replaces latitude and longitude from the resulting speed and heading. All nine final state entries therefore lose dependence on the proposed model state.

The diagnostic passed all-zero model predictions and predictions of 9999 in every feature into this path. The maximum final state difference was exactly 0.0 in enroute, approach, and arrival examples. This isolates the controller and integrator behavior without relying on stochastic model inference. Both batch and realtime paths call this same prediction function.

The existing model fitting and inference still consume compute. A paper claiming that this blend improves generated trajectories would require a revised connection between learned controls and integration, followed by a model-removal experiment showing measurable changes. A suitable design is a bounded learned residual around the nominal controller, with final constraints applied after combining them. The residual scale and blend weights should be selected on validation data. This is a proposed model change, with evaluation still required.

### Training and live time intervals differ

**High.** The current files contain the following data.

| Split | Trajectories | Rows | Noninitial sample interval |
|---|---:|---:|---:|
| Train | 7,000 | 4,679,549 | 20 seconds |
| Validation | 1,500 | 997,352 | 20 seconds |
| Test | 1,500 | 1,006,999 | 20 seconds |

The GRU uses 30 rows to predict one subsequent observation. At training resolution, its input spans 580 seconds. The live seed spans 290 seconds, and the live step is 10 seconds. The nine model features omit a timestep input. HGB and TabPFN also learn next-observed controls from the 20-second examples. This establishes a distribution shift in the reviewed runtime. Its accuracy cost needs measurement once learned outputs affect the aircraft.

Resolve it by fitting and evaluating a consistent 10-second representation, or explicitly conditioning a model trained on multiple intervals on elapsed time and prediction horizon. Preserve original observations and label any resampling or interpolation in the experimental dataset.

### Split isolation is correct for trajectory identity

**Verified strength.** All 6,683,900 current split rows have `source_type=synthetic`. Train, validation, and test share zero trajectory IDs. Model metadata reports the matching 7,000/1,500/1,500 division. The generator assigns splits by ordered trajectory metadata, and the V5 normalization calculation reads training data.

This demonstrates identity separation. Route, aircraft, and generator-family independence require additional tests. Synthetic test performance measures generalization within this generator distribution. Operational accuracy needs a separately collected observed test set. Existing dataset notes describe the earlier real source as sparse airport FIDS observations, which constrain full-flight validation.

The saved GRU metadata includes a best validation loss of approximately 0.005899 for normalized one-step prediction. Physical errors in kilometres, feet, or seconds cannot be inferred from that scalar alone. Save the exact training data manifest, checkpoint hash, feature order, normalization, software versions, and validation protocol together before producing comparative results.

### Seed integration is reproducible and internally consistent

The audited VIDP to VABB example produced 30 deterministic rows at 10-second intervals with seed 42. The maximum altitude integration residual under the implemented trapezoidal vertical-rate rule was about 4.55e-13 ft. The acceleration residual was about 1.14e-15 kt/s. This supports the implementation of those numerical relations for that example.

The seed begins airborne at approximately 500 ft and 135 kt and reaches roughly 7,263 ft in the example. Every seed row is labelled `enroute`, including departure climb. For research, describe these as synthetic airborne initialization windows. Add phase labels that agree with the intended definition if phase becomes an evaluation target.

### Sparse TabPFN refresh changes the effective ensemble

The Compose worker requests a refresh interval of 1,200 live steps, equal to 200 simulated minutes. Its first cached TabPFN controls are populated using HGB predictions and refreshes are staggered across flights. Short flights can complete before their first genuine TabPFN inference. Report genuine TabPFN calls and cache age per flight before describing all flights as using three active specialists.

The primary `multimodel_controls` function starts a TabPFN timer but does not add the elapsed time or checkpoint count to the timing dictionary. The alternate checkpoint helper records those counters, but the reviewed primary prediction path calls `multimodel_controls`. Current printed component timings can therefore underreport TabPFN work. After the controller correction, refresh cadence can alter trajectories, so it belongs in the scientific run manifest and checkpoint compatibility rules.

### Simulation assumptions limit operational conclusions

Route capacity deliberately permits only one airborne aircraft per directed route and delays later departures until the previous planned arrival. This simplifies traffic and differs from airspace separation or airport runway capacity modelling. The engine can keep physically unfinished aircraft airborne beyond their planned arrival, creating a further case to measure against the schedule reservation assumption.

Weather and disruptions change scheduling and operational state. The reviewed trajectory function receives history, destination, and timestep without meteorological inputs. Claims about weather-conditioned flight dynamics require an additional model and data connection. Aircraft-specific thrust, drag, wind-relative speed, terrain clearance, and independent separation assurance also need explicit evaluation for an operational simulator paper.

### Runtime packaging and validation gaps

HGB and TabPFN are fitted during every fresh worker startup, and normalization is recalculated from the training Parquet file. The notebook loader also executes the earlier single-model demonstration cells before reaching the multi-model definitions. This increases startup cost and mixes executable demonstrations with service initialization. A later packaging change should export versioned fitted artifacts and importable inference functions.

The notebook's realtime state appends to its full NumPy window with `vstack` even though inference reads its last 30 rows. Long flights accumulate and repeatedly copy unused history. The outer V6 state and saved checkpoint use bounded histories, which does not bound the inner live array during a run.

After installing the `pika` dependency already declared by the worker, all 39 local simulation tests passed. The frontend suite completed 48 passing tests and two failures involving airport filter accessibility and expected arrival-status wording. These existing failures require maintenance before a claim that every repository test passes. The Docker frontend production build succeeded.

## Related research and ways to extend it

| Work | Relevant contribution | Practical use in this project |
|---|---|---|
| Hollmann and colleagues, Nature, 2025 | TabPFN demonstrates strong learning on small tabular datasets through a pretrained tabular foundation model | Establish the tabular specialist rationale. Compare data efficiency and runtime at controlled sample sizes. The result does not establish trajectory-generation performance. |
| Hodgkin, Pepper, and Thomas, 2025 | Probabilistic descent simulation combines learned aircraft parameters with BADA equations and evaluates held-out real trajectories | Adapt the parameter or residual learning pattern. Start with a limited descent task and use an accessible aircraft performance model where licensed BADA data is unavailable. |
| Hodgkin, Pepper, and Thomas, 2026 | Meteorological context conditions learned thrust and airspeed inside a physical trajectory model | A longer-term extension can add wind and atmospheric context to control features, then evaluate on matched weather observations. |
| Murad and Ruocco, ICNS 2025 | TimeVQVAE generates synthetic aircraft trajectories and evaluates statistical quality and simulator flyability | Use its evaluation approach and a generative sequence model baseline if pursuing full-flight distribution modelling. |
| Matsuda, Takeishi, and Yairi, 2026 | A flow-based generator conditions trajectories on surrounding traffic and evaluates operational consistency | Consider traffic-conditioned generation once basic learned control influence is established. |
| Olive and colleagues, ATM Seminar 2021 | A framework compares statistical realism and physical feasibility of generated trajectories | Use complementary metrics for distributional realism and dynamic feasibility. |

Sources are [the TabPFN paper](https://www.nature.com/articles/s41586-024-08328-6), [probabilistic descent](https://arxiv.org/abs/2504.02529), [meteorological conditioning](https://arxiv.org/abs/2601.03152), [TimeVQVAE](https://arxiv.org/abs/2504.09101), [flow-based generation](https://www.jstage.jst.go.jp/article/tjsass/69/1/69_T-25-07/_article/-char/en), and [the evaluation framework](https://repository.tudelft.nl/record/uuid:4f15d68f-1d24-4e31-927e-be9c810d2b40).

This search identified substantial prior work in hybrid and synthetic trajectory modelling. Combining familiar model names alone provides a weak novelty claim. A defensible contribution would be a measured improvement in data efficiency, physical feasibility, robustness, or inference cost under a clearly defined aviation task. The search does not establish that an identical approach has never been published.

## Proposed research directions

**Recommended first study.** Study physics-constrained residual prediction with tabular foundation models under limited aviation observations. The existing `V6_Physics_TabPFN_Flight_Trajectory.ipynb` already adds learned north, east, and altitude residuals to a constant-velocity baseline. This gives learned outputs a direct mathematical effect. It uses a trajectory-grouped split, which is a useful starting point.

Its `actual_horizon_min` feature needs a deployment definition. If derived from a future observation's arrival time, it introduces information unavailable for a fixed-horizon live forecast. Define requested horizons in advance, construct targets consistently, and evaluate each horizon separately. Introduce a validation set and an untouched temporal and route-held-out test protocol before tuning.

**Multi-model study.** After correcting the guidance path, test whether GRU plus HGB plus TabPFN improves trajectory forecasts over the strongest individual model when constraints, data, and runtime budget are held constant. A possible working title is “Physics Constrained Residual Ensembles for Aircraft Trajectory Prediction with Limited Observations.” Superiority is an experimental hypothesis.

**Systems study.** Measure reproducible world simulation, recovery, event delivery, and latency under traffic load. This can use the current messaging and checkpoint architecture. It needs a concrete systems research question and comparison with an existing simulator. BlueSky offers aircraft performance, traffic management, and conflict-management components that can support an external replay assessment. [BlueSky project](https://github.com/TUDelft-CNS-ATM/bluesky)

## Experiments needed for a paper

1. Freeze data provenance and a held-out observed test set. Divide trajectories before window creation. Hold out later dates and entire routes or airports in additional evaluations. Derive generator calibration and normalization exclusively from the permitted training partition.
2. Establish persistence, constant velocity or turn, deterministic guidance, GRU alone, HGB alone, and TabPFN alone baselines. Add pairwise ensembles and the full ensemble under identical constraints. Fit weights using validation trajectories only.
3. Evaluate fixed horizons such as 30 seconds, 1 minute, 5 minutes, and 10 minutes where observed coverage supports them. Report horizontal average and final displacement error in kilometres, altitude MAE in feet, arrival-time error in seconds, P95 error, and route-level summaries.
4. Evaluate recursive rollouts separately from one-step forecasts. Report destination capture, overshoot, timeout, speed and acceleration bounds, altitude and vertical-rate consistency, heading and turn-rate consistency, and independent aircraft-envelope feasibility.
5. For synthetic distribution claims, measure route and phase-conditioned distributions, trajectory diversity, nearest-training-trajectory distance, and downstream performance when training on synthetic data and testing on real observations. Use uncertainty coverage and proper scoring rules if probabilistic outputs are introduced.
6. Run model-removal and prediction-perturbation experiments after the guidance correction. Measure how often each specialist influences the final controls and how often constraints clip its proposal.
7. Sweep TabPFN training samples at 100, 500, 1,000, and 5,000, then test refresh intervals against predictive error and latency. Record genuine calls, cache age, startup time, peak GPU memory, and per-tick P50/P95/P99 latency at several traffic levels.
8. Repeat with at least five prespecified seeds where computationally feasible. Use trajectory-level paired bootstrap confidence intervals so repeated windows do not count as independent flights. Choose the primary metric before inspecting the final test results.

Begin with a pilot containing roughly 100 observed test flights across several routes if the available data supports it. Scale the final sample based on uncertainty and subgroup coverage. These are proposed pilot parameters, with dataset availability and precision determining the eventual study size.

## Publication routes

| Venue | Fit and readiness | Submission and cost considerations |
|---|---|---|
| ICNS 2027 | Strong aviation fit for a focused methods or validation study | The current call lists 30 November 2026 as the extended abstract deadline and 6–8 April 2027 as the event dates. Abstracts are 250–750 words, final papers have a 15-page maximum, and accepted presenters must register and attend in person. Budget registration and travel separately. |
| IEEE Transactions on Intelligent Transportation Systems | An ambitious target for substantial transportation methodology with convincing observed-data evaluation | Regular papers have a suggested 10-page length. The current society page lists optional OA at $2,495 for 2026 submissions and $2,995 for 2027 submissions, with $175 per excess page. A traditional publication route is available. |
| Journal of Open Aviation Science | A particularly relevant option for a reproducible aviation methods, software, or replication study | Diamond open access with no APC. Requires its LaTeX template, an open data statement and reproducibility statement. Software articles require publicly available software under an open-source licence. Reviews and reviewer identities are open. |
| arXiv | A practical working-paper route once methods and limitations are accurately documented | Submission is free and may require endorsement. A preprint can establish a public version while later journal or conference review is pursued. |

Sources are [the ICNS call](https://i-cns.org/2027/call-2027/), [ICNS author instructions](https://i-cns.org/icns-2027/author-instructions/), [IEEE T-ITS author information](https://ieee-itss.org/pub/t-its/), [Journal of Open Aviation Science](https://journals.open.tudelft.nl/joas), [its submission requirements](https://journals.open.tudelft.nl/joas/about/submissions), and [arXiv submission guidance](https://info.arxiv.org/help/submit/index.html).

The ICNS abstract deadline is ten days after this review date. Its instructions permit anticipated results, which must be identified accurately. Current defects and missing observed validation make a completed journal submission premature.

A paper outline can proceed through the aviation task and research question, related work, data provenance and split design, physical baseline, learned residual architecture, experimental protocol, accuracy and feasibility results, runtime and cost results, model-removal analysis, and limitations. Populate result sections with measured findings after the proposed experiments.

## SageMaker feasibility and example budget

AWS lists SageMaker AI in its current Free Tier service catalogue. The Free plan operates for up to six months or until credits are exhausted. The account-specific GPU quota, instance availability, credit expiry, and eligible usage must be checked in the intended region. The service's published short trial lists specific CPU instance allowances. Those allowances do not establish free GPU hours. [AWS Free Tier](https://aws.amazon.com/free/), [Free Tier FAQ](https://aws.amazon.com/free/free-tier-faqs/), [SageMaker pricing](https://aws.amazon.com/sagemaker/ai/pricing/), [regional quotas](https://docs.aws.amazon.com/sagemaker/latest/dg/regions-quotas.html)

**Best initial fit.** Use one bounded SageMaker Processing job with the existing custom worker image, an explicit maximum runtime, and S3 inputs and outputs. Run a small batch of trajectories or a bounded number of realtime ticks. The current continuous command uses `--realtime-ticks 0`, so it needs a finite stop condition for this research workflow. Start without API and RabbitMQ arguments for batch experiments, avoiding external service dependencies. [Custom processing containers](https://docs.aws.amazon.com/sagemaker/latest/dg/processing-container-run-scripts.html)

**Live hosting requires additional work.** The simulation image is a stateful command-line worker. A SageMaker inference endpoint expects an HTTP prediction contract on port 8080 with health checks and invocation handling. The .NET API, PostgreSQL, RabbitMQ, and website still need their own hosting arrangement. For a live simulation, define state ownership, checkpoint storage, retry behavior, and request bounds before exposing a prediction endpoint. [SageMaker inference container contract](https://docs.aws.amazon.com/sagemaker/latest/dg/your-algorithms-inference-code.html)

Prior Labs also provides a SageMaker Marketplace route for TabPFN. That route deploys the TabPFN model with its own requirements and licensing. It does not package this project's entire ensemble and simulation. Marketplace software-charge eligibility needs separate credit verification if that route is selected. [Prior Labs SageMaker integration](https://docs.priorlabs.ai/integrations/sagemaker)

### Verified compute prices and credit duration

The AWS public price list checked on 20 November 2026 reports the following on-demand Processing and Hosting prices for US East N. Virginia. Other regions have different rates and instance availability. GPU fit remains to be benchmarked on the selected cloud instance. [AWS public SageMaker price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonSageMaker/current/us-east-1/index.json)

| Instance | Compute per hour | Two-hour pilot | 100 hours | 24 hours every day for 30 days | Hours from $160 before other costs |
|---|---:|---:|---:|---:|---:|
| ml.g4dn.xlarge | $0.736 | $1.47 | $73.60 | $529.92 | 217.4 |
| ml.g5.xlarge | $1.408 | $2.82 | $140.80 | $1,013.76 | 113.6 |

These calculations multiply the published hourly price by elapsed hours. Storage, image registry, logs, requests, data transfer, and supporting services reduce the available compute budget. Cold startup and specialist fitting also consume paid instance time. The rate extract is saved in `docs/aws-price-check-2026-11-20.json`.

For planning, reserve $20 of the $160 for supporting costs and contingency. The remaining $140 would cover about 190.2 hours at the g4dn rate or 99.4 hours at the g5 rate. A 50-hour experiment budget would consume $36.80 or $70.40 of GPU compute respectively. The $20 reserve is a proposed allocation, with actual supporting costs depending on storage volume, region, and architecture.

The reference system used an RTX 4050 Laptop GPU with roughly 6 GB memory. The three required synthetic Parquet splits total approximately 963 MiB on disk, and the saved GRU checkpoint is approximately 2.6 MiB. TabPFN weights and the CUDA image add further storage. The existing image installs CUDA-enabled PyTorch and runs three TabPFN regressors. A cloud test should measure peak memory and checkpoint latency before selecting instance size. Once the controller defect is corrected, compare a CPU physics baseline with GPU inference so the paper can quantify the extra compute's benefit.

### Concrete deployment sequence

1. In AWS Billing, verify the available credit, its expiry, the eligible services and the intended region. Check that the chosen GPU instance has an available Processing quota. Service availability and quota approval determine whether the proposed instance can launch on this account.
2. Freeze the local code and data manifest. Export fitted specialist artifacts and normalization, then validate a normal local inference run using those versions. Keep the TabPFN token in runtime credentials and exclude it from image layers and uploaded source.
3. Push the worker image to ECR and upload the required data and model artifacts to S3 in the same region. Replace local bind mounts with Processing inputs. Map output and checkpoint paths to configured Processing outputs or durable storage. The current batch output path is under the code directory and needs explicit collection.
4. Run a two-hour maximum pilot with one instance and a finite flight count. Capture startup duration, GPU memory, failure logs, trajectories, and cost. Save outputs to S3 when the job finishes. Confirm the selected image's CUDA compatibility on that instance.
5. Compare metrics locally, then schedule the experiment matrix within the proposed compute allocation. Stop or delete any separately created endpoint or interactive app when its test is complete. Retain only the artifacts needed for reproducibility.
6. For a later live demonstration, price the API, database, messaging, and frontend alongside the worker. Set the service duration and shutdown behavior before launch. At the reference rates, the example budget covers a bounded experiment.

This assessment prepares the hosting plan. Actual AWS resource creation, quota approval, and cloud execution remain outside the scope of this assessment. Model changes and publication experiments remain proposed work beyond this independent review.

## Local run verification

The frontend, .NET API, PostgreSQL, RabbitMQ, and CUDA simulation worker were rebuilt or started successfully. The frontend now has a Dockerfile and an Nginx configuration for client-side routes, and Compose starts it at `http://localhost:5173`. The API responds at `http://localhost:8080/health`. Docker build inputs exclude local environment files, node_modules, and generated frontend output.

The worker loaded the GRU and fitted the HGB and TabPFN specialists on the RTX 4050. Notebook setup took 51.56 seconds. It provisioned 4,320 scheduled flights and reached live tick 60 with 15 active aircraft. A sampled flight's covered-path API returned 49 stored observations. The browser showed updating aircraft, flight information, and a connected simulation clock. The measured run used a synthetic December timetable and a 1,200-step TabPFN refresh interval. A screenshot is saved as `docs/running-app-2026-11-20.jpg`.

The model guidance behavior identified in this audit remains part of the running code. The review and reproducible diagnostics document the issue, while the proposed scientific model changes require the experiments described above.
