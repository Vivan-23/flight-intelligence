"""V6 realtime API server bootstrap."""

from datetime import datetime, timezone

from .api import create_app
from .realtime import RealtimeWorld
from .simulation import build_seven_weeks, flatten


# Build the deterministic/stochastic V6 world.
SIMULATION = build_seven_weeks(
    start_date="2026-09-07",
    seed=42,
)

# Start with all seven weeks available to the realtime layer.
# V5 trajectories are attached separately when available.
FLIGHTS = flatten(SIMULATION["weeks"])


# For now the API starts with flight states but without V5 trajectories.
#
# This is deliberate:
# - V6 world creation is cheap.
# - V5/TabPFN inference is expensive.
# - We will attach the V5 trajectory provider in the next step.
WORLD = RealtimeWorld(
    FLIGHTS,
    trajectories={},
    now=datetime.now(timezone.utc),
    interval_seconds=5,
    horizon_seconds=60,
)


app = create_app(WORLD)