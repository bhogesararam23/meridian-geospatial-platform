"""Compose local scheduler pieces into a multi-worker admission plan.

Plans ticket distribution across registered workers without a message
bus. Does not bypass dataset authorization or invent worker capacity.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .idempotency_store import plan_idempotency_filter
from .backpressure_plan import plan_backpressure
from .quota_enforce import plan_and_filter


def plan_distributed_schedule(
        *,
        tickets: Sequence[Mapping],
        workers: Sequence[Mapping],
        completed_keys: Sequence[str] | None = None,
        max_inflight: int = 32,
        max_pending: int | None = None,
        sources: Sequence[Mapping] | None = None,
        global_inflight: int = 8,
        inflight_count: int = 0,
) -> dict:
    """Admit and assign tickets to workers by capability affinity.

    Assignment prefers workers listing the ticket ``kind`` in
    capabilities; otherwise round-robin over healthy workers. Never
    executes work and never opens a message bus.
    """
    # 1) Idempotency filter — then rehydrate full ticket fields for quota
    filt = plan_idempotency_filter(
        tickets,
        completed_keys or [],
    )
    accept_keys = {
        str(row.get("idempotency_key") or row.get("job_id") or "")
        for row in (filt.get("accept") or [])
        if isinstance(row, Mapping)
    }
    accept = []
    for raw in tickets:
        if not isinstance(raw, Mapping):
            continue
        key = str(raw.get("idempotency_key") or raw.get("job_id") or "")
        if key in accept_keys:
            accept.append(dict(raw))

    # 2) Optional per-source quota
    quota_report = None
    if sources is not None:
        quota_report = plan_and_filter(
            accept,
            sources,
            global_inflight=global_inflight,
        )
        filtered = quota_report.get("filter") or {}
        accepted_ids = {
            str(r.get("job_id") or "")
            for r in (filtered.get("accepted") or [])
            if isinstance(r, Mapping)
        }
        accept = [
            t for t in accept
            if str(t.get("job_id") or "") in accepted_ids
        ]

    # 3) Backpressure on remaining queue length
    pending = len(accept)
    bp = plan_backpressure(
        pending_count=pending,
        inflight_count=int(inflight_count),
        max_pending=int(max_pending) if max_pending is not None else max(1, pending + 1),
        max_inflight=int(max_inflight),
    )

    healthy = []
    for w in workers:
        if not isinstance(w, Mapping):
            continue
        wid = str(w.get("worker_id") or w.get("id") or "").strip()
        if not wid:
            continue
        if w.get("healthy") is False or w.get("draining") is True:
            continue
        caps = w.get("capabilities") or w.get("kinds") or []
        if isinstance(caps, str):
            caps = [caps]
        healthy.append({
            "worker_id": wid,
            "capabilities": [str(c) for c in caps if str(c).strip()],
            "region_id": w.get("region_id"),
        })

    base = {
        "idempotency": filt,
        "quota": quota_report,
        "backpressure": bp,
        "executed": False,
        "bus": None,
        "authorization_bypassed": False,
        "note": (
            "Distributed schedule plan only — composes idempotency + "
            "quota + backpressure; no Kafka/NATS/gRPC; does not "
            "authorize datasets or execute work."
        ),
    }

    if not healthy:
        return {
            **base,
            "ok": False,
            "reason": "no_healthy_workers",
            "assignments": [],
            "assignment_count": 0,
            "worker_count": 0,
        }

    if str(bp.get("action") or "") == "pause_admit":
        return {
            **base,
            "ok": True,
            "reason": "backpressure_pause",
            "assignments": [],
            "assignment_count": 0,
            "worker_count": len(healthy),
        }

    assignments = []
    rr = 0
    for ticket in accept:
        kind = str(ticket.get("kind") or "").strip()
        chosen = None
        if kind:
            for w in healthy:
                caps = w["capabilities"]
                if not caps or kind in caps:
                    chosen = w
                    break
        if chosen is None:
            chosen = healthy[rr % len(healthy)]
            rr += 1
        assignments.append({
            "job_id": ticket.get("job_id"),
            "idempotency_key": ticket.get("idempotency_key"),
            "kind": kind or None,
            "dataset_id": ticket.get("dataset_id"),
            "worker_id": chosen["worker_id"],
            "region_id": chosen.get("region_id"),
        })

    return {
        **base,
        "ok": True,
        "reason": None,
        "assignments": assignments,
        "assignment_count": len(assignments),
        "worker_count": len(healthy),
    }
