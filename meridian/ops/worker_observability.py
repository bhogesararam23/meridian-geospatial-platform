"""Acquire worker observability signal plans (file tickets, no bus).

Extends ops.observability_plan for scheduler/worker heartbeats, leases,
DLQ depth, and backpressure actions without inventing scrape targets.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from .observability_plan import plan_observability, score_observability


WORKER_SIGNALS = (
    "registry_heartbeat_fresh",
    "lease_expiry_count",
    "dlq_depth",
    "backpressure_action",
    "cancel_requested_honoured",
    "retry_budget_exhausted_count",
)


def plan_worker_observability(
        *,
        include_traces: bool = False,
) -> dict:
    """Compose base acquire observability with worker-specific signals."""
    base = plan_observability(
        services=("acquire_scheduler", "acquire_worker"),
        include_traces=include_traces,
        include_logs=True,
    )
    extra = [{"id": sid, "status": "pending", "required": True}
             for sid in WORKER_SIGNALS]
    for svc in base.get("services") or []:
        if not isinstance(svc, Mapping):
            continue
        signals = list(svc.get("signals") or [])
        signals.extend(dict(s) for s in extra)
        svc["signals"] = signals
        svc["complete"] = False
    return {
        **base,
        "worker_signal_ids": list(WORKER_SIGNALS),
        "message_bus": False,
        "note": (
            "Worker observability plan only — file registry/tickets; no "
            "Kafka/NATS/gRPC; does not invent Prometheus targets."
        ),
    }


def score_worker_observability(plan: Mapping, evidence: Mapping) -> dict:
    """Score nested service evidence plus worker-specific keys."""
    base = score_observability(plan, evidence)
    ev = dict(evidence or {})
    missing_worker = [
        sid for sid in (plan.get("worker_signal_ids") or WORKER_SIGNALS)
        if ev.get(sid) in (None, "", False)
    ]
    return {
        **base,
        "worker_missing": missing_worker,
        "worker_complete": len(missing_worker) == 0,
        "complete": bool(base.get("complete")) and len(missing_worker) == 0,
        "note": (
            "Worker observability score only — config presence alone is not "
            "a live multi-worker drill."
        ),
    }
