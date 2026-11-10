"""Atomic local checkpoints of a complete simulation tick.

The snapshot stores only known data, not notebook-defined Python objects.
The file must remain private to the worker: pickle is not a trusted interchange
format and loading files written by another party can execute code.
"""
from __future__ import annotations

import os
import pickle
import tempfile
import random
import numpy as np
import torch
from pathlib import Path

VERSION = 1


def capture(engine, predictor, *, prefix, signature, run_id=None, pending_snapshot=None, pending_command=None):
    states = {}
    for fid, recursive in engine.states.items():
        v5 = predictor.states[fid]
        states[fid] = {
            "history": recursive.history,
            "now": recursive.now,
            "v5": {
                "window": v5.window[-recursive.history_rows:].copy(),
                "timestamp": v5.timestamp,
                "step": v5.step,
                "reached": v5.reached,
                "tabpfn_cache": v5.tabpfn_cache.copy(),
                "last_output": v5.last_output,
            },
        }
    return {"version": VERSION, "prefix": prefix, "signature": signature,
            "now": engine.now, "tick": engine.tick_number,
            "flights": list(engine.flights.values()),
            "completed": set(engine.completed), "states": states,
            "run_id": run_id, "pending_snapshot": pending_snapshot,
            "pending_command": pending_command,
            "rng": {"python": random.getstate(), "numpy": np.random.get_state(),
                    "torch": torch.get_rng_state(),
                    "cuda": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None}}


def save_atomic(path, snapshot):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".checkpoint-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            pickle.dump(snapshot, f, protocol=pickle.HIGHEST_PROTOCOL)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load(path, signature):
    with open(path, "rb") as f:
        snapshot = pickle.load(f)
    saved_signature = snapshot.get("signature")
    # A TabPFN refresh cadence changes performance only. It does not alter the
    # flight schedule, model weights, or simulated world time, so resume is safe.
    compatible_signature = dict(saved_signature or {})
    requested_signature = dict(signature or {})
    compatible_signature.pop("tabpfn_interval", None)
    requested_signature.pop("tabpfn_interval", None)
    if snapshot.get("version") != VERSION or compatible_signature != requested_signature:
        raise ValueError("Checkpoint does not match this simulation configuration")
    if not snapshot.get("prefix") or not snapshot.get("states"):
        raise ValueError("Checkpoint is incomplete")
    return snapshot


def restore(engine, predictor, snapshot):
    if set(engine.flights) != set(snapshot["states"]):
        raise ValueError("Checkpoint flight set does not match rebuilt simulation")
    for fid, saved in snapshot["states"].items():
        state = engine.states[fid]
        state.history = saved["history"]
        state.now = saved["now"]
        v5 = predictor.states[fid]
        for name, value in saved["v5"].items():
            setattr(v5, name, value)
    engine.now = snapshot["now"]
    engine.tick_number = snapshot["tick"]
    engine.completed = set(snapshot["completed"])
    rng=snapshot.get("rng")
    if rng:
        random.setstate(rng["python"])
        np.random.set_state(rng["numpy"])
        torch.set_rng_state(rng["torch"])
        if rng["cuda"] is not None:
            if not torch.cuda.is_available() or len(rng["cuda"]) != torch.cuda.device_count():
                raise ValueError("Checkpoint CUDA device configuration does not match")
            torch.cuda.set_rng_state_all(rng["cuda"])
