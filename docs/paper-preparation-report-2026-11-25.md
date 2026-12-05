# Paper preparation report

Date: 25 November 2026

## Scope

The project is being prepared as research software for a synthetic air traffic simulation paper. The three work streams are a reproducible installation, a performance study and a disruption scenario. The findings below distinguish completed checks from remaining work.

## Reproducible installation

The tracked GRU checkpoint is present. The original training, validation and test Parquet splits are separate assets. The demo builder `scripts/build_demo_splits.py` generates three small deterministic synthetic splits using example routes and generic aircraft assumptions. It refuses to overwrite an existing output directory.

The demo check generated 30 trajectories, with 9,822 training rows, 1,719 validation rows and 2,400 test rows. Checks found disjoint trajectory identifiers and finite features. A HistGradientBoosting model fit and predicted successfully and all five test trajectories supplied valid 30-row windows to the notebook's seed-selection functions.

This dataset is illustrative and does not reproduce the reference training corpus or historical benchmark results. A complete clean-install Docker run using it remains to be verified. Before release, the project needs a selected open-source licence and confirmation of redistribution rights for the checkpoint and any data. Publish the exact benchmark data or provide a reproducible equivalent when reporting results.

## Performance study

The intended study compares repeated runs at several active-aircraft counts and reports hardware, image and source versions, workload, sample counts, median and 95th-percentile tick duration and the fraction of sampled ticks exceeding one second. The existing `scripts/bench/tick_profile.py` samples logged ticks every 30 ticks. Its per-load summaries omit checkpoint ticks, so those summaries must be identified as sampled, with checkpoint durations reported separately.

Existing benchmark files predate the current code and cannot establish current performance. Fresh samples are required before reporting a performance result. Compare batch and per-flight execution only with matched workloads and verify semantic equivalence.

## Disruption scenario

The weather-control unit test passed in an isolated environment with mocked backend connections. For one generated flight departing VIDP, applying a FOG event with a 20-minute delay and a 60-minute window moved the departure from 2026-11-30 05:30 UTC to 05:50 UTC. This confirms the in-memory schedule change in that controlled example. It does not establish that the event was persisted or displayed in the browser. An end-to-end scenario must observe the command status, persisted schedule and map or airport schedule in a live run.

## Runtime state

Starting Docker Desktop caused the existing services to resume automatically. The worker reported an incompatible checkpoint, archived it under a dated incompatible filename and started a new run. The saved checkpoint was preserved. Data and checkpoint volumes were not intentionally deleted. Inspect the run and checkpoint before future recovery or reset operations.

## Publication status

No paper has been submitted. The code changes and demonstration require review, full clean-install validation, an appropriate licence, verified redistribution rights, and publication to the intended repository. JOAS requires public open-source software and accessible supporting data or an open alternative, along with reproducibility and open-data statements.
## Live observations on 25 November

A 20-minute delay was submitted through the running control API for synthetic flight UK2962, Jakarta (WIII) to Mumbai (VABB), in run r73d9bfe72a. The command status became APPLIED. The flight API returned scheduled departure 2026-12-14 10:01 UTC, actual departure 10:21 UTC and delayMinutes 20. This confirms the command and persisted API record. Browser presentation has not been verified.

The tick profiler captured 47 sampled ticks from the running system, of which 2 exceeded the one-second budget. Among the 23 sampled checkpoint ticks, median checkpoint duration was 0.388 seconds and the maximum was 2.581 seconds. The 175–199 active-aircraft bucket contained 5 non-checkpoint samples with median 0.130 seconds and maximum 0.140 seconds. This is a single run with small and uneven samples, not a repeated controlled scaling study. Tick logs are sampled every 30 ticks and these values cannot establish rates across all ticks. Raw samples were saved locally to outputs/bench/tick_profile_2026-11-25.csv.