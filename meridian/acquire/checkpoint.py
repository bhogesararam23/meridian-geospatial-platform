"""Checkpoint recovery planning for distributed acquire jobs.

Resumes from caller-supplied ticket/idempotency snapshots without a
message bus. Does not authorize datasets or invent completed work.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from collections.abc import Mapping, Sequence

from . import job_protocol as JP


TERMINAL = set(JP.TERMINAL)


def load_ticket_snapshot(path: str | Path) -> dict:
    """Load a job ticket JSON file; returns ok=False on missing/invalid."""
    p = Path(path)
    if not p.is_file():
        return {"ok": False, "reason": "missing", "path": str(p)}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return {"ok": False, "reason": str(e), "path": str(p)}
    if not isinstance(data, Mapping):
        return {"ok": False, "reason": "not_mapping", "path": str(p)}
    return {"ok": True, "path": str(p), "ticket": dict(data)}


def plan_checkpoint_recovery(
        *,
        tickets: Sequence[Mapping[str, Any]],
        completed_idempotency_keys: Sequence[str] | None = None,
) -> dict:
    """Classify tickets into resume / skip / dead-letter / cancel sets."""
    done = {str(k) for k in (completed_idempotency_keys or []) if str(k)}
    resume: list = []
    skip: list = []
    dead: list = []
    cancel: list = []
    invalid: list = []
    for raw in tickets:
        if not isinstance(raw, Mapping):
            invalid.append({"reason": "not_mapping"})
            continue
        t = dict(raw)
        jid = str(t.get("job_id") or "")
        key = str(t.get("idempotency_key") or jid or "")
        status = str(t.get("status") or "")
        row = {
            "job_id": jid or None,
            "idempotency_key": key or None,
            "status": status or None,
        }
        if t.get("cancel_requested") or status == "cancelled":
            cancel.append(row)
            continue
        if status == "dead_letter":
            dead.append(row)
            continue
        if key and key in done:
            skip.append({**row, "reason": "idempotency_hit"})
            continue
        if status in ("succeeded", "skipped"):
            skip.append({**row, "reason": f"terminal:{status}"})
            continue
        if status in ("failed",) and key and key in done:
            skip.append({**row, "reason": "idempotency_hit_after_fail"})
            continue
        # leased / running / retry_wait / pending / failed without done key
        resume.append(row)
    dlq = None
    if dead:
        from .dlq_plan import plan_dlq_actions
        dead_tickets = [
            t for t in tickets
            if isinstance(t, Mapping) and str(t.get("status") or "") == "dead_letter"
        ]
        dlq = plan_dlq_actions(dead_tickets, allow_replay=False)
    from .lease_recovery import plan_lease_recovery
    leases = plan_lease_recovery(tickets)
    return {
        "ok": True,
        "resume": resume,
        "resume_count": len(resume),
        "skip": skip,
        "skip_count": len(skip),
        "dead_letter": dead,
        "dead_letter_count": len(dead),
        "dlq_plan": dlq,
        "lease_recovery": leases,
        "cancel": cancel,
        "cancel_count": len(cancel),
        "invalid_count": len(invalid),
        "executed": False,
        "note": (
            "Checkpoint recovery plan only — does not mutate tickets or "
            "start workers; honour idempotency_keys from caller snapshot; "
            "DLQ replay stays opt-in via acquire.dlq_plan; lease reclaim "
            "stays opt-in via acquire.lease_recovery."
        ),
    }


def plan_from_ticket_dir(
        ticket_dir: str | Path,
        *,
        completed_idempotency_keys: Sequence[str] | None = None,
        glob: str = "*.json",
) -> dict:
    """Load ``*.json`` tickets from a directory and plan recovery."""
    root = Path(ticket_dir)
    tickets = []
    load_errors = []
    if root.is_dir():
        for p in sorted(root.glob(glob)):
            loaded = load_ticket_snapshot(p)
            if loaded.get("ok"):
                tickets.append(loaded["ticket"])
            else:
                load_errors.append(loaded)
    plan = plan_checkpoint_recovery(
        tickets=tickets,
        completed_idempotency_keys=completed_idempotency_keys,
    )
    plan["ticket_dir"] = str(root)
    plan["loaded_count"] = len(tickets)
    plan["load_errors"] = load_errors
    return plan
