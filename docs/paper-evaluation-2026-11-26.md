# Research software preparation and evaluation

Date: 26 November 2026

## Purpose

This report records preparation of Flight Intelligence for an open aviation software paper. The system generates synthetic schedules and flight positions, streams updates through RabbitMQ and an ASP.NET Core API, and displays the results in a React map. Trajectory results should be interpreted as synthetic.

## Reproducible data and worker

The repository tracks the GRU checkpoint. The original synthetic training corpus is a separate asset. The new `scripts/build_demo_splits.py` generates an illustrative set with generic routes and aircraft assumptions, and refuses to overwrite an existing output directory. The default seed produced 30 trajectories and 9,822 training, 1,719 validation and 2,400 test observations. Trajectory identifiers did not overlap across splits, the features were finite, HGB fitting succeeded and five test trajectories passed the notebook seed-window check.

An isolated CUDA worker container ran one flight using the generated dataset and tracked checkpoint. It fit the HGB models, generated 165 points and reported arrival capture. Setup took 8.75 seconds and the flight took 3.24 seconds in this single run. This is an illustrative startup test, not a reference benchmark or a prediction-accuracy result. Replacing the reference data changes normalization and HGB fitting.

## Scenario demonstration

A 20-minute delay was submitted through the live API for synthetic Vistara UK2962 from Jakarta to Mumbai. The command returned APPLIED. The API record showed the original departure at 10:01 UTC and adjusted departure at 10:21 UTC on 14 December 2026. On 26 November the browser flight detail for the same run and flight ID displayed a 20-minute delay and the same scheduled and adjusted times. It showed recorded telemetry and a connected state.

## Performance observations

The main environment used an NVIDIA GeForce RTX 4050 Laptop GPU with approximately 6 GB memory and Intel Core i7-12650H CPU. The current scenario used traffic multiplier 6. The live logs record one sampled tick every 30 ticks. A 24-hour log extraction contained 134 samples from the available log history. Of these, four sampled ticks exceeded one second. The 175–199 active-aircraft bucket contained 30 non-checkpoint samples, with 0.135 seconds median and 0.401 seconds observed 95th percentile. The 65 sampled checkpoint ticks had median checkpoint time 0.410 seconds and maximum 2.581 seconds. The per-bucket summary excludes checkpoint ticks, and the overrun count includes them. These are observational samples, with uneven load groups and no independent full-system repetitions. They do not establish the full distribution of every tick or end-to-end browser latency. The extracted rows are in [paper-tick-samples-2026-11-26.csv](paper-tick-samples-2026-11-26.csv).

The separate `scripts/bench/engine_overhead.py` uses a trivial predictor and measures engine bookkeeping without real ML inference, messaging or database work. Each trial measured 200 ticks following 600 warm-up ticks. Traffic multiplier 2 produced 58–72 active flights. Three trials gave median 16.9, 12.7 and 14.1 ms and 95th percentiles 37.7, 32.2 and 20.3 ms. Traffic multiplier 4 produced 83–101 active flights. Two trials gave median 21.8 and 24.5 ms and 95th percentiles 34.1 and 34.3 ms. Trials overlapped background activity including Docker image builds and tests, so they are preliminary. They are not comparable to full-system timings.

A paper-quality evaluation still needs repeated, controlled end-to-end runs at defined aircraft counts, adequate samples, preserved environment and data versions, and instrumentation of all ticks and downstream latency. Report checkpoint work alongside ordinary ticks.

## Test results

The simulation suite passed 65 tests. The frontend suite passed 61 tests across 15 files. The isolated one-flight worker test completed successfully. These checks were performed against the local workspace and installed dependencies.

## Publication requirements

Before a JOAS software submission, select an open-source licence and verify redistribution rights for the checkpoint and any data. Publish the complete intended code and a runnable example with accessible data, retain the benchmark inputs and outputs, and use the journal's manuscript template and required statements. A licence and rights have not been established by this work. No journal submission was made.
## Isolated fresh-build check

An isolated directory was created from the tracked HEAD archive, with the new uncommitted demo builder copied into it and the generated demo splits supplied. Docker Compose built all five images from that source and started separate services with dedicated ports and volumes. A two-flight realtime scenario loaded the GRU, fitted HGB, provisioned the catalogue and published states. The isolated API returned two persisted flight states. Model setup was 6.71 seconds on that run. The test containers were stopped after verification and their volumes were retained.

The isolated frontend image built successfully. Its build defaults to the normal host API port 8080, so the alternate-port isolated frontend was not verified against its separate API at port 18080. The live browser scenario above exercised the existing deployment. This check used a local source archive with the new builder copied in, rather than a public GitHub download. The demo builder and documentation remain uncommitted and unpublished.