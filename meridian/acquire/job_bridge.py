"""Bridge ``meridian-job-v1`` envelopes into AcquireScheduler tickets.

Does not execute work. Flattens protocol fields so the existing scheduler
lease/idempo/drain path can run without a message bus. Authorization
still happens before enqueue.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence

from meridian.acquire import job_protocol as JP


def scheduler_ticket_from_job(job: Mapping[str, Any]) -> dict:
    """Convert a validated job ticket into a scheduler ticket mapping.

    Raises ``ValueError`` when the envelope is invalid or should be refused.
    """
    v = JP.validate_ticket(job)
    if not v["ok"]:
        raise ValueError("; ".join(v["errors"]))
    t = dict(v["ticket"])
    if t.get("cancel_requested") or t.get("status") in JP.TERMINAL:
        raise ValueError(
            f"job {t.get('job_id')} not schedulable "
            f"(status={t.get('status')}, cancel={t.get('cancel_requested')})"
        )
    payload = dict(t.get("payload") or {})
    out = {
        **payload,
        "dataset_id": t.get("dataset_id") or payload.get("dataset_id"),
        "idempotency_key": t.get("idempotency_key"),
        "lease_key": t.get("idempotency_key"),
        "job_id": t.get("job_id"),
        "kind": t.get("kind"),
        "job_protocol": t.get("protocol"),
        "max_attempts": t.get("max_attempts"),
        "retry_budget_s": t.get("retry_budget_s"),
        "attempt": t.get("attempt"),
    }
    return out


def prepare_scheduler_batch(
        jobs: Sequence[Mapping[str, Any]],
) -> dict:
    """Validate many jobs; return schedulable tickets + refusals."""
    ready, refused = [], []
    for i, job in enumerate(jobs):
        try:
            ready.append({
                "index": i,
                "ticket": scheduler_ticket_from_job(job),
                "job_id": job.get("job_id"),
            })
        except (ValueError, TypeError) as e:
            refused.append({
                "index": i,
                "job_id": job.get("job_id") if isinstance(job, Mapping) else None,
                "error": str(e),
            })
    return {
        "ok": True,
        "ready_count": len(ready),
        "refused_count": len(refused),
        "ready": ready,
        "refused": refused,
        "note": (
            "Bridge only — callers must still authorize datasets before "
            "AcquireScheduler.run; no Kafka/NATS/gRPC."
        ),
    }
