# Simulation

The V6 simulation builds a synthetic aviation schedule and applies delays, cancellations, weather and operational events. The worker creates a 30-point seed for each active flight and loads trajectory functions from the V5 notebook.

## Running the application

Follow the [project setup guide](../../README.md) to prepare the data and start the Docker services. The worker entry point is `run_v6.py`. The Compose configuration selects scenario 2, starts a continuous simulation and publishes updates through RabbitMQ.

For a schedule-only check, run the following from this directory using Python 3.12.

```sh
python -c "from v6_simulation import build_base_week, validate_schedule; flights = build_base_week('2026-12-07'); print(len(flights), validate_schedule(flights, week=1).ok)"
```

The expected output is `1204 True`. The detailed [architecture reference](../../PROJECT_HANDOFF.md) describes the models, seed generation, scheduling, messages and checkpoints.
