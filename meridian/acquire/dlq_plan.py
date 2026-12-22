"""Dead-letter queue inventory and replay planning for acquire jobs.

Operates on caller-supplied meridian-job-v1 tickets. Does not mutate
tickets, authorize datasets, or invent infinite retries.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence

from . import job_protocol as JP


def inventory_dead_letters(tickets: Sequence[Mapping[str, Any]]) -> dict:
    """List tickets in ``dead_letter`` status with last_error summaries."""
    rows = []
    invalid = 0
    for raw in tickets:
        if not isinstance(raw, Mapping):
            invalid += 1
            continue
        if str(raw.get("status") or "") != "dead_letter":
            continue
        rows.append({
            "job_id": raw.get("job_id"),
            "kind": raw.get("kind"),
            "idempotency_key": raw.get("idempotency_key"),
            "dataset_id": raw.get("dataset_id"),
            "attempt": raw.get("attempt"),
            "max_attempts": raw.get("max_attempts"),
            "last_error": raw.get("last_error"),
            "cancel_requested": bool(raw.get("cancel_requested")),
        })
    return {
        "ok": True,
        "dead_letter_count": len(rows),
        "invalid_count": invalid,
        "items": rows,
        "note": (
            "DLQ inventory only — does not delete or replay tickets."
        ),
    }


def plan_dlq_actions(
        tickets: Sequence[Mapping[str, Any]],
        *,
        allow_replay: bool = False,
        require_owner_ack: bool = True,
) -> dict:
    """Classify dead-letter tickets into quarantine vs replay-eligible.

    Replay stays opt-in and still requires owner acknowledgement. Tickets
    that exhausted ``max_attempts`` or requested cancel stay quarantined.
    """
    inv = inventory_dead_letters(tickets)
    quarantine = []
    replay = []
    for item in inv["items"]:
        attempt = int(item.get("attempt") or 0)
        max_a = int(item.get("max_attempts") or 1)
        cancel = bool(item.get("cancel_requested"))
        exhausted = attempt >= max_a
        if cancel or exhausted or not allow_replay or require_owner_ack:
            quarantine.append({
                **item,
                "action": "quarantine",
                "reason": (
                    "cancel_requested" if cancel else
                    "attempts_exhausted" if exhausted else
                    "owner_ack_required" if require_owner_ack else
                    "replay_disabled"
                ),
            })
        else:
            replay.append({
                **item,
                "action": "replay",
                "reason": "eligible_after_ack",
            })
    return {
        "ok": True,
        "protocol": JP.PROTOCOL_VERSION,
        "dead_letter_count": inv["dead_letter_count"],
        "quarantine": quarantine,
        "quarantine_count": len(quarantine),
        "replay": replay,
        "replay_count": len(replay),
        "allow_replay": bool(allow_replay),
        "require_owner_ack": bool(require_owner_ack),
        "executed": False,
        "note": (
            "DLQ action plan only — does not mutate tickets or bypass "
            "Python dataset authorization; replay never auto-runs."
        ),
    }


def plan_retry_budget_gate(
        ticket: Mapping[str, Any],
        *,
        elapsed_s: float,
) -> dict:
    """Refuse further retries when attempt or wall-clock budget is spent."""
    if not isinstance(ticket, Mapping):
        return {"ok": False, "allowed": False, "reason": "not_mapping"}
    try:
        attempt = int(ticket.get("attempt") or 0)
        max_a = int(ticket.get("max_attempts") or 1)
        budget = float(ticket.get("retry_budget_s") or 0.0)
    except (TypeError, ValueError):
        return {"ok": False, "allowed": False, "reason": "bad_budget_fields"}
    if ticket.get("cancel_requested"):
        return {
            "ok": True,
            "allowed": False,
            "reason": "cancel_requested",
            "attempt": attempt,
            "max_attempts": max_a,
        }
    if attempt >= max_a:
        return {
            "ok": True,
            "allowed": False,
            "reason": "max_attempts",
            "attempt": attempt,
            "max_attempts": max_a,
            "suggest_status": "dead_letter",
        }
    if budget > 0 and float(elapsed_s) >= budget:
        return {
            "ok": True,
            "allowed": False,
            "reason": "retry_budget_exhausted",
            "elapsed_s": float(elapsed_s),
            "retry_budget_s": budget,
            "suggest_status": "dead_letter",
        }
    return {
        "ok": True,
        "allowed": True,
        "reason": None,
        "attempt": attempt,
        "max_attempts": max_a,
        "elapsed_s": float(elapsed_s),
        "retry_budget_s": budget,
        "remaining_budget_s": max(0.0, budget - float(elapsed_s)) if budget else None,
    }
