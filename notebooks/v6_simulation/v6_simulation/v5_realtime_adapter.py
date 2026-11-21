"""Adapter between V5's notebook-owned realtime states and V6's predictor API."""

from __future__ import annotations

import inspect
from typing import Any, Callable, Dict, Mapping

import pandas as pd


class FlightCompleted(Exception):
    """The predictor has reached its destination and has no next observation."""


class V5RealtimePredictor:
    """Expose loaded V5 realtime states as the callback expected by V6.

    ``states`` must contain one V5 ``RealTimeFlightState`` per V6 flight ID.
    ``update`` is the V5 notebook's ``realtime_update_flight`` function after
    it has loaded the shared ML models.  Keeping the models in the notebook
    process prevents a second copy of GRU/HGB/TabPFN from being loaded.
    """

    def __init__(
        self,
        states: Mapping[str, Any],
        update: Callable[..., Any],
        *,
        update_batch: Callable[..., Any] | None = None,
        step_seconds: int = 10,
        tabpfn_interval: int = 75,
    ) -> None:
        if step_seconds <= 0:
            raise ValueError("step_seconds must be > 0")
        self.states = dict(states)
        self.update = update
        self.update_batch = update_batch
        if update_batch is None:
            # Hide step_batch so the engine falls back to per-flight calls.
            self.step_batch = None
        self.step_seconds = step_seconds
        self.tabpfn_interval = max(1, int(tabpfn_interval))
        # Accumulated notebook timing (gru/hgb/tabpfn/physics seconds, refreshes).
        self.timing: Dict[str, float] = {}
        self._supports_tabpfn_interval = (
            "tabpfn_interval" in inspect.signature(update).parameters
        )

    def __call__(self, history: pd.DataFrame, _destination_lat: float, _destination_lon: float) -> pd.DataFrame:
        if "trajectory_id" not in history.columns:
            raise ValueError("V5 history must contain trajectory_id")
        flight_id = str(history.iloc[-1]["trajectory_id"])
        state = self.states.get(flight_id)
        if state is None:
            raise KeyError(f"No loaded V5 realtime state for {flight_id}")

        kwargs = {"step_seconds": self.step_seconds}
        if self._supports_tabpfn_interval:
            kwargs["tabpfn_interval"] = self.tabpfn_interval
        output, timing = self.update(state, **kwargs)
        for key, value in (timing or {}).items():
            self.timing[key] = self.timing.get(key, 0.0) + float(value)
        if getattr(state, "reached", False):
            raise FlightCompleted(flight_id)
        if output is None:
            raise RuntimeError(f"V5 returned no observation for {flight_id}")
        if float(output["dt_sec"]) != float(self.step_seconds):
            raise RuntimeError("V5 output violated the fixed world-clock step")
        return pd.DataFrame([output])

    def step_batch(self, flight_ids):
        """Advance several flights with one batched model call.

        Returns {flight_id: output dict}, with None for flights that reached
        their destination (no further observation).
        """
        states = []
        for flight_id in flight_ids:
            state = self.states.get(flight_id)
            if state is None:
                raise KeyError(f"No loaded V5 realtime state for {flight_id}")
            states.append(state)
        outputs, timing = self.update_batch(
            states, tabpfn_interval=self.tabpfn_interval, step_seconds=self.step_seconds
        )
        for key, value in (timing or {}).items():
            self.timing[key] = self.timing.get(key, 0.0) + float(value)
        results = {}
        for flight_id, state in zip(flight_ids, states):
            if getattr(state, "reached", False):
                results[flight_id] = None
                continue
            output = outputs.get(state.flight_id)
            if output is None:
                raise RuntimeError(f"V5 returned no observation for {flight_id}")
            if float(output["dt_sec"]) != float(self.step_seconds):
                raise RuntimeError("V5 output violated the fixed world-clock step")
            results[flight_id] = output
        return results
