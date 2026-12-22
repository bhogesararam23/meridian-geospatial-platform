"""Parallel extract + distributed schedule composition (offline).

Plans member extract work assigned across registered workers without
bypassing authorization or inventing completions.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .parallel_extract import plan_parallel_extract
from .distributed_schedule import plan_distributed_schedule


def plan_parallel_schedule(
        *,
        members: Sequence[str | Mapping],
        dataset_id: str,
        workers: Sequence[Mapping],
        max_workers: int = 4,
        batch_size: int = 64,
        completed_keys: Sequence[str] | None = None,
) -> dict:
    """Compose parallel extract tickets then distribute to live workers."""
    extract = plan_parallel_extract(
        members=members,
        dataset_id=dataset_id,
        max_workers=max_workers,
        batch_size=batch_size,
    )
    tickets = []
    for slot in extract.get("slots") or []:
        if not isinstance(slot, Mapping):
            continue
        for job in slot.get("jobs") or []:
            if not isinstance(job, Mapping):
                continue
            jid = str(job.get("job_id") or "").strip()
            tickets.append({
                "job_id": jid,
                "kind": job.get("kind") or "extract_member",
                "idempotency_key": jid,
                "dataset_id": job.get("dataset_id") or dataset_id,
                "member": job.get("member"),
            })
    schedule = plan_distributed_schedule(
        tickets=tickets,
        workers=workers,
        completed_keys=completed_keys,
        sources=[{
            "dataset_id": dataset_id,
            "max_inflight": max_workers,
        }],
    )
    return {
        "ok": bool(schedule.get("ok")),
        "dataset_id": str(dataset_id),
        "extract": extract,
        "schedule": schedule,
        "assignment_count": schedule.get("assignment_count") or 0,
        "executed": False,
        "bus": None,
        "authorization_bypassed": False,
        "note": (
            "Parallel schedule composition only — does not authorize "
            "datasets, invent completions, or open a message bus."
        ),
    }
