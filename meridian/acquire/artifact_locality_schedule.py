"""Bind acquire tickets to geographic locality then schedule (offline).

Composes geo_compute locality assignments with distributed_schedule
without a message bus or blob copies.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from meridian.geo_compute.locality import plan_locality_assignments
from .distributed_schedule import plan_distributed_schedule


def plan_artifact_locality_schedule(
        *,
        tickets: Sequence[Mapping],
        workers: Sequence[Mapping],
        completed_keys: Sequence[str] | None = None,
) -> dict:
    """Prefer workers whose region matches ticket region_id hints."""
    region_ids = []
    for t in tickets:
        if isinstance(t, Mapping):
            rid = str(t.get("region_id") or "").strip()
            if rid:
                region_ids.append(rid)
    locality = plan_locality_assignments(
        region_ids=region_ids,
        workers=workers,
    ) if region_ids else None
    schedule = plan_distributed_schedule(
        tickets=tickets,
        workers=workers,
        completed_keys=completed_keys,
    )
    return {
        "ok": bool(schedule.get("ok")),
        "locality": locality,
        "schedule": schedule,
        "assignment_count": schedule.get("assignment_count") or 0,
        "executed": False,
        "bus": None,
        "blobs_copied": False,
        "authorization_bypassed": False,
        "note": (
            "Artifact locality schedule composition only — does not copy "
            "blobs or open a message bus."
        ),
    }
