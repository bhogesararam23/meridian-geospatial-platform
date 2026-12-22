"""Compose checkpoint recovery with distributed schedule (offline).

Resumes from checkpointed tickets into worker assignments without a bus
or inventing completions.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .checkpoint import plan_checkpoint_recovery
from .distributed_schedule import plan_distributed_schedule


def plan_checkpoint_schedule(
        *,
        tickets: Sequence[Mapping],
        workers: Sequence[Mapping],
        completed_keys: Sequence[str] | None = None,
) -> dict:
    """Recover checkpointable tickets then distribute to workers."""
    recovery = plan_checkpoint_recovery(
        tickets=tickets,
        completed_idempotency_keys=completed_keys,
    )
    resume = list(recovery.get("resume") or [])
    # Rehydrate full ticket fields for scheduling
    resume_ids = {
        str(r.get("job_id") or "")
        for r in resume
        if isinstance(r, Mapping)
    }
    hydrated = [
        dict(t) for t in tickets
        if isinstance(t, Mapping) and str(t.get("job_id") or "") in resume_ids
    ]
    schedule = plan_distributed_schedule(
        tickets=hydrated,
        workers=workers,
        completed_keys=completed_keys,
    )
    return {
        "ok": bool(schedule.get("ok")),
        "checkpoint": recovery,
        "schedule": schedule,
        "assignment_count": schedule.get("assignment_count") or 0,
        "executed": False,
        "bus": None,
        "completions_invented": False,
        "authorization_bypassed": False,
        "note": (
            "Checkpoint schedule composition only — does not invent "
            "completions or open a message bus."
        ),
    }
