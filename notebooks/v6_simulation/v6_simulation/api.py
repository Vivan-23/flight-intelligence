"""Frontend/backend-facing HTTP API for the V6 realtime state layer."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, HTTPException, Query

from .realtime import RealtimeWorld


def create_app(world: RealtimeWorld) -> FastAPI:
    """Create an API bound to an already-loaded realtime world.

    Model loading and V5 inference intentionally stay outside FastAPI. The
    process that owns ``world`` can refresh/replace prediction buffers without
    making the HTTP layer load the ML models per request.
    """
    app = FastAPI(
        title="V6 Flight Intelligence API",
        version="1.0.0",
        description="Realtime synthetic flight state and buffered trajectory API.",
    )

    @app.get("/api/v1/health")
    def health():
        return {
            "status": "ok",
            "flights_loaded": len(world.flights),
            "interval_seconds": world.interval_seconds,
            "prediction_horizon_seconds": world.horizon_seconds,
        }

    @app.get("/api/v1/flights")
    def flights():
        return {
            "timestamp": _world_timestamp(world),
            "count": len(world.flights),
            "flights": world.list_flights(),
        }

    @app.get("/api/v1/flights/{flight_id}")
    def flight(flight_id: str):
        payload = world.get_flight(flight_id)
        if payload is None:
            raise HTTPException(status_code=404, detail="Flight not found")
        return payload

    @app.get("/api/v1/flights/{flight_id}/trajectory")
    def flight_trajectory(
        flight_id: str,
        horizon_seconds: Optional[int] = Query(None, ge=5, le=3600),
    ):
        payload = world.get_flight(flight_id)
        if payload is None:
            raise HTTPException(status_code=404, detail="Flight not found")

        prediction = payload["prediction"]
        if horizon_seconds is not None:
            points = [
                point
                for point in prediction["points"]
                if point["timestamp"] <= _plus_seconds_iso(
                    payload["timestamp"], horizon_seconds
                )
            ]
            prediction = {
                **prediction,
                "horizon_seconds": horizon_seconds,
                "points": points,
            }

        return {
            "flight_id": payload["flight_id"],
            "timestamp": payload["timestamp"],
            "current": payload["current"],
            "prediction": prediction,
        }

    @app.post("/api/v1/simulation/tick")
    def tick(seconds: int = Query(5, ge=1, le=300)):
        """Advance synthetic simulation time.

        This endpoint is a development/control hook. In production the
        simulation worker should call ``RealtimeWorld.tick()`` itself and the
        frontend should remain read-only.
        """
        snapshots = world.tick(seconds)
        return {
            "advanced_seconds": seconds,
            "count": len(snapshots),
            "flights": snapshots,
        }

    return app


def _world_timestamp(world: RealtimeWorld) -> str:
    if not world._states:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    first = next(iter(world._states.values()))
    return first.now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _plus_seconds_iso(value: str, seconds: int) -> str:
    from datetime import timedelta

    dt = datetime.fromisoformat(value.replace("Z", "+00:00")) + timedelta(seconds=seconds)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
