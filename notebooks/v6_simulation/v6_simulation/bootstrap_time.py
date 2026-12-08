"""Resolve a portable first-run simulation calendar.

The worker keeps its resolved base date in its durable checkpoint.  A fresh
installation may use ``auto`` so the selected simulated week begins on the
machine's current UTC date, rather than on the date used to publish a release.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Mapping, Optional


def resolve_base_start_date(
    requested: str,
    *,
    week: int,
    existing_signature: Optional[Mapping[str, object]] = None,
    now: Optional[datetime] = None,
) -> str:
    """Return the seven-week catalogue base date as an ISO date string.

    ``auto`` deliberately retains the date stored in a compatible checkpoint,
    which makes later restarts continue the same simulated world.  With no
    checkpoint, it back-calculates the base date so the requested week starts
    today in UTC.
    """
    if week < 1 or week > 7:
        raise ValueError("week must be between 1 and 7")

    value = requested.strip().lower()
    if value != "auto":
        return date.fromisoformat(requested).isoformat()

    stored = existing_signature.get("start_date") if existing_signature else None
    if isinstance(stored, str):
        try:
            return date.fromisoformat(stored).isoformat()
        except ValueError:
            pass

    current = now or datetime.now(timezone.utc)
    return (current.date() - timedelta(days=7 * (week - 1))).isoformat()
