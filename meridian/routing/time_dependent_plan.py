"""Time-dependent routing planning (feed-admission aware).

Plans profile windows only when a lawful feed descriptor is supplied.
Does not invent GTFS schedules or enable time-dependent costs in production.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .time_dependent import time_dependent_ready


def plan_time_dependent_profiles(
        *,
        feed: Mapping | None,
        windows: Sequence[Mapping] | None = None,
) -> dict:
    """Emit TD profile windows gated on ``time_dependent_ready(feed)``."""
    ready = time_dependent_ready(feed)
    if not ready.get("ready"):
        return {
            "ok": False,
            "error": ready.get("error") or "feed_not_ready",
            "feed": ready,
            "window_count": 0,
            "windows": [],
            "executed": False,
            "production_enabled": False,
            "note": (
                "Feed not admitted — do not invent GTFS; see "
                "time_dependent.validate_feed_descriptor."
            ),
        }
    rows = []
    for w in windows or []:
        if not isinstance(w, Mapping):
            continue
        start = w.get("start_hhmm") or w.get("start")
        end = w.get("end_hhmm") or w.get("end")
        if start is None or end is None:
            continue
        rows.append({
            "window_id": str(w.get("window_id") or f"{start}-{end}"),
            "start": str(start),
            "end": str(end),
            "profile": str(w.get("profile") or "car"),
        })
    return {
        "ok": True,
        "feed": ready.get("feed"),
        "window_count": len(rows),
        "windows": rows,
        "executed": False,
        "production_enabled": False,
        "note": (
            "TD profile plan only — does not load GTFS or enable "
            "time-dependent costs in the HTTP router."
        ),
    }
