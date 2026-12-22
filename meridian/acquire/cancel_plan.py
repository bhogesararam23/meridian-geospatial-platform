"""Work cancellation planning for meridian-job-v1 tickets.

Propagates cancel_requested across active tickets without a message bus.
Does not invent cancellations or bypass authorization.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence

from . import job_protocol as JP


def plan_cancel_jobs(
        tickets: Sequence[Mapping[str, Any]],
        *,
        job_ids: Sequence[str] | None = None,
        idempotency_keys: Sequence[str] | None = None,
        cancel_all_active: bool = False,
) -> dict:
    """Mark which tickets should receive cancel_requested=True."""
    want_ids = {str(x) for x in (job_ids or []) if str(x).strip()}
    want_keys = {str(x) for x in (idempotency_keys or []) if str(x).strip()}
    if not cancel_all_active and not want_ids and not want_keys:
        raise ValueError(
            "provide job_ids, idempotency_keys, or cancel_all_active=True")

    cancel, skip, already = [], [], []
    for raw in tickets:
        if not isinstance(raw, Mapping):
            skip.append({"reason": "not_mapping"})
            continue
        t = dict(raw)
        jid = str(t.get("job_id") or "")
        key = str(t.get("idempotency_key") or "")
        status = str(t.get("status") or "")
        row = {"job_id": jid or None, "idempotency_key": key or None,
               "status": status or None}
        matched = (
            cancel_all_active
            or (jid and jid in want_ids)
            or (key and key in want_keys)
        )
        if not matched:
            skip.append({**row, "reason": "not_selected"})
            continue
        if status in JP.TERMINAL:
            skip.append({**row, "reason": f"terminal:{status}"})
            continue
        if t.get("cancel_requested"):
            already.append(row)
            continue
        cancel.append(row)
    return {
        "ok": True,
        "protocol": JP.PROTOCOL_VERSION,
        "cancel": cancel,
        "cancel_count": len(cancel),
        "already_requested": already,
        "already_count": len(already),
        "skip": skip,
        "skip_count": len(skip),
        "executed": False,
        "note": (
            "Cancel plan only — does not mutate tickets; workers must honour "
            "cancel_requested on next lease/heartbeat."
        ),
    }


def apply_cancel_flags(
        tickets: Sequence[Mapping[str, Any]],
        plan: Mapping,
) -> dict:
    """Return ticket copies with cancel_requested set for planned jobs.

    Still ``executed=False`` relative to durable storage — callers write.
    """
    want = {
        str(r.get("job_id"))
        for r in (plan.get("cancel") or [])
        if isinstance(r, Mapping) and r.get("job_id")
    }
    out = []
    changed = 0
    for raw in tickets:
        if not isinstance(raw, Mapping):
            continue
        if str(raw.get("job_id") or "") in want:
            out.append(JP.request_cancel(raw))
            changed += 1
        else:
            out.append(dict(raw))
    return {
        "ok": True,
        "tickets": out,
        "changed_count": changed,
        "executed": False,
        "note": (
            "In-memory cancel flags only — write tickets explicitly to persist."
        ),
    }
