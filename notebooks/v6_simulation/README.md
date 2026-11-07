# V6 — Synthetic Aviation World + V5 Trajectory Engine

## Architecture

```text
30-airport network
      |
      v
canonical 7-day BASE WEEK
      |
      +-----------------------------+
      |                             |
      v                             |
Week 2 = base + stochastic events   |
Week 3 = base + stochastic events   |
...                                 |
Week 7 = base + stochastic events   |
      |                             |
      +-----------------------------+
                    |
                    v
             Flight instances
                    |
                    v
          existing V5 trajectory engine
       (Physics + GRU + HGB + TabPFN)
```

The **base week is created once**. Weeks 2–7 are derived from the exact same base week with a deterministic seed and stochastic operational changes.

### Important behavior

- Base services are preserved; randomization does **not** replace the whole schedule.
- Cancellations remove an instance operationally but keep its base identity.
- Delays modify `actual_departure` / `actual_arrival`.
- Weather, congestion, operational disruptions and natural disasters are explicit events/fields.
- Extra flights are marked `extra_flight=True`.
- Every generated week is independently reproducible from its seed.
- Validation checks structural integrity, duplicate IDs, route validity, time consistency, airport load, and aircraft turnaround conflicts.
- V5 is an adapter boundary. V6 does not duplicate or modify the working V5 model.

## Run

From this directory:

```bash
python run_v6.py
python -m unittest discover -s tests -v
```

## V5 integration

The adapter is deliberately shaped around the V5 function you already have:

```python
from v6_simulation.v5_adapter import V5TrajectoryAdapter, run_v5_batch

def seed_builder(flight):
    # Return the 30-point physical seed DataFrame for this flight.
    # Build it from your trained/validated seed pool or seed-generation layer.
    return make_30_point_seed(flight)

adapter = V5TrajectoryAdapter(
    seed_builder=seed_builder,
    generator=generate_complete_flight_v5_multimodel,
)

trajectories = run_v5_batch(
    sim["weeks"][1],
    adapter,
    max_steps=3000,
    tabpfn_interval=19,
)
```

V6 therefore supplies an arbitrary list of flight instances to the same V5 engine.
The scheduler does not care whether V5 receives 10, 100, 1,000 or more flights.

The batch runner is intentionally sequential because the current V5/TabPFN stack is
GPU/model-state heavy. The correct production optimization is to load V5 once and
reuse its models, not to spawn one model process per flight.

## Run

```bash
python run_v6.py
python -m unittest discover -s tests -v
```

## Outputs

`run_v6.py` writes:

- `outputs/week_01_flight_instances.csv` … `week_07_flight_instances.csv`
- `outputs/week_01_events.json` … `week_07_events.json`
- `outputs/validation_summary.json`

Live APIs are intentionally not required. They can later be attached as optional
observation/validation providers.
