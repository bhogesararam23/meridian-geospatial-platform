"""Parallel extract schedule + worker recovery composition (offline).

Plans extract fan-out then recovery for stale workers without inventing
owners or opening a message bus.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .parallel_schedule import plan_parallel_schedule
from .worker_recovery import plan_worker_recovery


def plan_parallel_extract_recovery(
        *,
        members: Sequence[str | Mapping],
        dataset_id: str,
        workers: Sequence[Mapping],
        stale_worker_ids: Sequence[str] | None = None,
        max_workers: int = 4,
        batch_size: int = 64,
        completed_keys: Sequence[str] | None = None,
        allow_dlq_replay: bool = False,
) -> dict:
    """Compose parallel extract schedule with optional worker recovery."""
    schedule = plan_parallel_schedule(
        members=members,
        dataset_id=dataset_id,
        workers=workers,
        max_workers=max_workers,
        batch_size=batch_size,
        completed_keys=completed_keys,
    )
    tickets = []
    for assignment in (schedule.get("schedule") or {}).get("assignments") or []:
        if isinstance(assignment, Mapping):
            tickets.append(dict(assignment))
    # Also fold raw extract tickets so recovery sees pending work.
    for slot in (schedule.get("extract") or {}).get("slots") or []:
        if not isinstance(slot, Mapping):
            continue
        for job in slot.get("jobs") or []:
            if isinstance(job, Mapping):
                tickets.append(dict(job))
    recovery = plan_worker_recovery(
        tickets=tickets,
        stale_worker_ids=stale_worker_ids,
        allow_dlq_replay=allow_dlq_replay,
    )
    return {
        "ok": bool(schedule.get("ok")),
        "dataset_id": str(dataset_id),
        "schedule": schedule,
        "recovery": recovery,
        "executed": False,
        "owners_invented": False,
        "bus": None,
        "authorization_bypassed": False,
        "note": (
            "Parallel extract recovery compose only — file-lease model "
            "retained; no Kafka/NATS/gRPC bus; does not invent owners."
        ),
    }
