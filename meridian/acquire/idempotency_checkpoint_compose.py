"""Compose idempotency filter with checkpoint recovery planning.

File-lease model retained — no message bus; does not invent completions.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence

from .checkpoint import plan_checkpoint_recovery
from .idempotency_store import plan_idempotency_filter


def compose_idempotency_checkpoint(
        *,
        tickets: Sequence[Mapping[str, Any]],
        completed_keys: Sequence[str] | None = None,
) -> dict:
    """Fold idempotency accept/skip with checkpoint resume/skip/DLQ classes."""
    filt = plan_idempotency_filter(
        tickets,
        completed_keys or [],
    )
    checkpoint = plan_checkpoint_recovery(
        tickets=tickets,
        completed_idempotency_keys=completed_keys,
    )
    return {
        "ok": True,
        "idempotency": filt,
        "checkpoint": checkpoint,
        "executed": False,
        "completions_invented": False,
        "bus": None,
        "authorization_bypassed": False,
        "note": (
            "Idempotency + checkpoint compose only — file-lease model; "
            "no Kafka/NATS/gRPC; does not invent completed work."
        ),
    }
