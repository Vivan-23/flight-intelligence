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
import copy
import warnings
import numpy as np
import torch
from pathlib import Path

# 2: V5 window holds the full bounded GRU history (not only 30 rows).
# 3: model ensemble is GRU + HGB; V5 states carry no tabular-model cache.
VERSION = 3


def _has_started(engine, fid):
    """True once a flight has emitted or will emit at the next tick."""
    flight = engine.flights[fid]
    return fid in engine.completed or engine.now >= _as_utc(flight.actual_departure)


def _as_utc(value):
    import pandas as pd
    return pd.Timestamp(value).tz_convert("UTC") if pd.Timestamp(value).tzinfo else pd.Timestamp(value).tz_localize("UTC")


def capture(engine, predictor, *, prefix, signature, run_id=None, pending_snapshot=None, pending_command=None):
    # Flights that have not departed are still exactly their seed, which the
    # worker rebuilds at startup before restoring, so they are not stored.
    states = {}
    for fid, recursive in engine.states.items():
        # Landed flights never step again: membership in `completed` is enough.
        if not _has_started(engine, fid) or fid in engine.completed:
            continue
        v5 = predictor.states[fid]
        states[fid] = {
            "history": recursive.materialize(),
            "now": recursive.now,
            "v5": {
                # The notebook bounds this to one strided GRU window.
                "window": v5.window.copy(),
                "timestamp": v5.timestamp,
                "step": v5.step,
                "reached": v5.reached,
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


def previous_path(path):
    target = Path(path)
    return target.with_name(target.name + ".prev")


def exists(path):
    """True if a checkpoint (or its previous copy, after an interrupted save) exists."""
    return Path(path).exists() or previous_path(path).exists()


def save_atomic(path, snapshot):
    """Write atomically, keeping the last good checkpoint as ``<name>.prev``.

    Returns the size in bytes of the new checkpoint.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".checkpoint-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            pickle.dump(snapshot, f, protocol=pickle.HIGHEST_PROTOCOL)
            f.flush()
            os.fsync(f.fileno())
        size = os.path.getsize(temporary)
        if target.exists():
            os.replace(target, previous_path(target))
        os.replace(temporary, target)
        return size
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class IncompatibleCheckpoint(ValueError):
    """The checkpoint was written by a different configuration or format."""


def archive_incompatible(path):
    """Move an incompatible checkpoint aside (never delete it) and return the new path."""
    from datetime import datetime, timezone
    source = Path(path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = source.with_name(f"{source.name}.incompatible-{stamp}")
    if source.exists():
        os.replace(source, target)
    previous = previous_path(source)
    if previous.exists():
        os.replace(previous, previous.with_name(f"{previous.name}.incompatible-{stamp}"))
    return target


def _read(path):
    with open(path, "rb") as f:
        return pickle.load(f)


def peek_signature(path):
    """Read a local checkpoint signature without validating its full state.

    Checkpoints are private worker files and use pickle, so this must never be
    used on a file supplied by an untrusted party.  It lets an ``auto`` start
    reuse the date selected on the first boot before the schedule is rebuilt.
    """
    target = Path(path)
    try:
        snapshot = _read(target)
    except (OSError, EOFError, pickle.UnpicklingError, AttributeError, ValueError):
        snapshot = _read(previous_path(target))
    signature = snapshot.get("signature")
    return signature if isinstance(signature, dict) else None


def rebase_template(snapshot, target_now):
    """Clone a trusted release template and shift it to ``target_now``.

    Checkpoints use pickle and are never an untrusted interchange format. This
    function is limited to templates released with this repository. It keeps
    flight progress and schedule offsets intact while moving the simulated
    calendar to a new machine's first-boot time.
    """
    import pandas as pd
    from datetime import date, datetime

    rebased = copy.deepcopy(snapshot)
    source_now = _as_utc(rebased["now"])
    target = _as_utc(target_now)
    delta = target - source_now

    def shift(value):
        if isinstance(value, pd.Timestamp):
            return value + delta
        if isinstance(value, datetime):
            return value + delta
        return value

    for flight in rebased["flights"]:
        for name in (
            "scheduled_departure", "scheduled_arrival",
            "actual_departure", "actual_arrival",
        ):
            setattr(flight, name, shift(getattr(flight, name)))

    for saved in rebased["states"].values():
        history = saved["history"]
        history["timestamp_utc"] = pd.to_datetime(
            history["timestamp_utc"], utc=True
        ) + delta
        saved["now"] = shift(saved["now"])
        saved["v5"]["timestamp"] = shift(saved["v5"]["timestamp"])

    def shift_nested(value):
        if isinstance(value, dict):
            return {key: shift_nested(item) for key, item in value.items()}
        if isinstance(value, list):
            return [shift_nested(item) for item in value]
        if isinstance(value, tuple):
            return tuple(shift_nested(item) for item in value)
        return shift(value)

    rebased["now"] = target
    rebased["pending_snapshot"] = shift_nested(rebased.get("pending_snapshot"))
    rebased["pending_arrivals"] = shift_nested(rebased.get("pending_arrivals", []))

    signature = dict(rebased["signature"])
    source_date = date.fromisoformat(str(signature["start_date"]))
    signature["start_date"] = (source_date + delta).isoformat()
    rebased["signature"] = signature
    rebased["template"] = {
        "rebased_at": target.isoformat(),
        "source_simulation_time": source_now.isoformat(),
    }
    return rebased


def load(path, signature):
    """Load the newest readable checkpoint, falling back to ``<name>.prev``."""
    try:
        snapshot = _read(path)
    except (OSError, EOFError, pickle.UnpicklingError, AttributeError, ValueError) as exc:
        fallback = previous_path(path)
        if not fallback.exists():
            raise
        print(f"Checkpoint {path} is unreadable ({exc!r}); using {fallback}", flush=True)
        snapshot = _read(fallback)
    if snapshot.get("version") != VERSION or snapshot.get("signature") != signature:
        raise IncompatibleCheckpoint("Checkpoint does not match this simulation configuration")
    if not snapshot.get("prefix") or not snapshot.get("states"):
        raise ValueError("Checkpoint is incomplete")
    return snapshot


def restore(engine, predictor, snapshot):
    unknown = set(snapshot["states"]) - set(engine.flights)
    if unknown:
        raise ValueError("Checkpoint contains flights missing from the rebuilt simulation")
    engine.now = snapshot["now"]
    # Every flight absent from the checkpoint must still be waiting on its seed.
    completed = set(snapshot["completed"])
    missing_started = [
        fid for fid in engine.flights
        if fid not in snapshot["states"] and fid not in completed and _has_started(engine, fid)
        and engine.flights[fid].status != "CANCELLED"
    ]
    if missing_started:
        raise ValueError(f"Checkpoint lacks state for departed flights, e.g. {missing_started[0]}")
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
        if rng.get("cuda") is not None:
            if torch.cuda.is_available() and len(rng["cuda"]) == torch.cuda.device_count():
                torch.cuda.set_rng_state_all(rng["cuda"])
            else:
                warnings.warn("CUDA random state was not restored on this device; simulation continuity is retained, but results may differ slightly.", RuntimeWarning)
