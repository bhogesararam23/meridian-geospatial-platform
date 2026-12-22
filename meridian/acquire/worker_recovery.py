"""Worker recovery composition: lease expiry + cancel + DLQ (offline).

Plans recovery actions when workers disappear without inventing owners
or auto-writing tickets to a bus.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence

from .lease_recovery import plan_lease_recovery
from .cancel_plan import plan_cancel_jobs
from .dlq_plan import plan_dlq_actions


def plan_worker_recovery(
        *,
        tickets: Sequence[Mapping[str, Any]],
        stale_worker_ids: Sequence[str] | None = None,
        now: float | None = None,
        cancel_job_ids: Sequence[str] | None = None,
        allow_dlq_replay: bool = False,
) -> dict:
    """Compose lease requeue + optional cancel + DLQ for worker recovery."""
    stale = sorted({str(w).strip() for w in (stale_worker_ids or []) if str(w).strip()})
    # Prefer tickets owned by stale workers when classifying reclaim.
    scoped = list(tickets)
    if stale:
        scoped = [
            t for t in tickets
            if isinstance(t, Mapping)
            and (
                str(t.get("lease_owner") or "") in stale
                or str(t.get("worker_id") or "") in stale
                or str(t.get("status") or "") in ("dead_letter", "pending", "leased", "running")
            )
        ]
    lease_plan = plan_lease_recovery(scoped, now=now)
    cancel = None
    if cancel_job_ids:
        cancel = plan_cancel_jobs(tickets, job_ids=cancel_job_ids)
    dlq = plan_dlq_actions(tickets, allow_replay=allow_dlq_replay)
    return {
        "ok": True,
        "stale_worker_ids": stale,
        "lease_recovery": lease_plan,
        "cancel": cancel,
        "dlq": dlq,
        "executed": False,
        "owners_invented": False,
        "bus": None,
        "authorization_bypassed": False,
        "note": (
            "Worker recovery plan only — composes lease recovery + cancel "
            "+ DLQ; does not invent owners, auto-write tickets, or open a "
            "message bus."
        ),
    }
