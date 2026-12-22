"""Compose work cancellation with lease recovery (offline).

Propagates cancel_requested and reclaim expired leases without a bus.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .cancel_plan import plan_cancel_jobs
from .lease_recovery import plan_lease_recovery


def plan_cancel_recovery(
        *,
        tickets: Sequence[Mapping],
        cancel_job_ids: Sequence[str] | None = None,
        cancel_all_active: bool = False,
        now: float | None = None,
) -> dict:
    """Plan cancels then lease reclaim for the same ticket set."""
    cancel = plan_cancel_jobs(
        tickets,
        job_ids=cancel_job_ids,
        cancel_all_active=cancel_all_active,
    ) if (cancel_job_ids or cancel_all_active) else None
    leases = plan_lease_recovery(tickets, now=now)
    return {
        "ok": True,
        "cancel": cancel,
        "lease_recovery": leases,
        "executed": False,
        "bus": None,
        "authorization_bypassed": False,
        "note": (
            "Cancel+lease recovery composition only — does not invent "
            "cancellations or open a message bus."
        ),
    }
