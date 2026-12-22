"""Compose retry budgets with DLQ and backpressure (offline).

Plans whether further attempts are allowed without inventing infinite
retries or bypassing authorization.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .dlq_plan import plan_retry_budget_gate, plan_dlq_actions
from .backpressure_plan import plan_backpressure


def plan_retry_budget_compose(
        *,
        tickets: Sequence[Mapping],
        elapsed_s: float = 0.0,
        pending_count: int | None = None,
        inflight_count: int = 0,
        max_pending: int = 1000,
        max_inflight: int = 32,
) -> dict:
    """Gate retries per ticket then classify DLQ under optional backpressure."""
    budgets = []
    for raw in tickets:
        if not isinstance(raw, Mapping):
            continue
        budgets.append({
            "job_id": raw.get("job_id"),
            "gate": plan_retry_budget_gate(raw, elapsed_s=float(elapsed_s)),
        })
    dlq = plan_dlq_actions(tickets, allow_replay=False)
    pending = int(pending_count) if pending_count is not None else len(
        [t for t in tickets if isinstance(t, Mapping)
         and str(t.get("status") or "") in ("pending", "retry_wait", "")])
    bp = plan_backpressure(
        pending_count=pending,
        inflight_count=int(inflight_count),
        max_pending=int(max_pending),
        max_inflight=int(max_inflight),
    )
    return {
        "ok": True,
        "retry_budgets": budgets,
        "retry_budget_count": len(budgets),
        "dlq": dlq,
        "backpressure": bp,
        "executed": False,
        "infinite_retries": False,
        "authorization_bypassed": False,
        "bus": None,
        "note": (
            "Retry budget composition only — does not invent infinite "
            "retries, auto-replay DLQ, or open a message bus."
        ),
    }
