"""Lease expiry recovery planning for meridian-job-v1 tickets.

Reclaims expired leases without a message bus. Does not invent owners
or bypass authorization.
"""
from __future__ import annotations

import time
from typing import Any
from collections.abc import Mapping, Sequence

from . import job_protocol as JP


def plan_lease_recovery(
        tickets: Sequence[Mapping[str, Any]],
        *,
        now: float | None = None,
) -> dict:
    """Classify leased/running tickets into reclaim / active / terminal."""
    ts = float(now if now is not None else time.time())
    reclaim, active, terminal, skip = [], [], [], []
    for raw in tickets:
        if not isinstance(raw, Mapping):
            skip.append({"reason": "not_mapping"})
            continue
        t = dict(raw)
        jid = str(t.get("job_id") or "")
        status = str(t.get("status") or "")
        row = {
            "job_id": jid or None,
            "status": status or None,
            "lease_owner": t.get("lease_owner"),
            "lease_expires_at": t.get("lease_expires_at"),
        }
        if status in JP.TERMINAL:
            terminal.append(row)
            continue
        if t.get("cancel_requested"):
            reclaim.append({**row, "action": "cancel", "reason": "cancel_requested"})
            continue
        exp = t.get("lease_expires_at")
        if status in ("leased", "running") and exp is not None:
            try:
                if float(exp) <= ts:
                    reclaim.append({
                        **row,
                        "action": "requeue_pending",
                        "reason": "lease_expired",
                    })
                    continue
            except (TypeError, ValueError):
                reclaim.append({
                    **row,
                    "action": "requeue_pending",
                    "reason": "bad_lease_expires_at",
                })
                continue
        if status in ("leased", "running", "pending", "retry_wait"):
            active.append(row)
            continue
        skip.append({**row, "reason": "unhandled_status"})
    return {
        "ok": True,
        "protocol": JP.PROTOCOL_VERSION,
        "now": ts,
        "reclaim": reclaim,
        "reclaim_count": len(reclaim),
        "active": active,
        "active_count": len(active),
        "terminal": terminal,
        "terminal_count": len(terminal),
        "skip": skip,
        "skip_count": len(skip),
        "executed": False,
        "note": (
            "Lease recovery plan only — does not mutate tickets; reclaim "
            "means requeue to pending after owner review."
        ),
    }


def apply_requeue_pending(
        tickets: Sequence[Mapping[str, Any]],
        plan: Mapping,
) -> dict:
    """Return ticket copies requeued to pending for reclaim rows."""
    want = {
        str(r.get("job_id"))
        for r in (plan.get("reclaim") or [])
        if isinstance(r, Mapping)
        and r.get("action") == "requeue_pending"
        and r.get("job_id")
    }
    out = []
    changed = 0
    for raw in tickets:
        if not isinstance(raw, Mapping):
            continue
        t = dict(raw)
        if str(t.get("job_id") or "") in want:
            t["status"] = "pending"
            t["lease_owner"] = None
            t["lease_expires_at"] = None
            t["updated_at"] = time.time()
            changed += 1
        out.append(t)
    return {
        "ok": True,
        "tickets": out,
        "changed_count": changed,
        "executed": False,
        "note": (
            "In-memory requeue only — write tickets explicitly to persist."
        ),
    }
