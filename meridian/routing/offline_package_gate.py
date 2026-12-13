"""Offline navigation package readiness gate (opt-in structure verify).

Composes existing offline_nav / soft_mode / package checks into one
gate. Never auto-admits soft-mode or enables production flags.
"""
from __future__ import annotations

from typing import Mapping, Sequence


REQUIRED = (
    "mrgbin_or_package_present",
    "graph_qc_passed",
    "directionality_admitted_or_unknown_ok",
    "soft_mode_gate_reviewed",
    "structure_verify_opt_in_run",
)


def plan_offline_package_gate(*, package_id: str) -> dict:
    if not str(package_id).strip():
        raise ValueError("package_id required")
    return {
        "ok": True,
        "package_id": str(package_id),
        "steps": [
            {"id": sid, "status": "pending", "required": True}
            for sid in REQUIRED
        ],
        "production_ready": False,
        "complete": False,
        "note": (
            "Offline package gate only — soft_mode never production_ready; "
            "structure verify remains opt-in."
        ),
    }


def score_offline_package_gate(
        plan: Mapping,
        evidence: Mapping,
        *,
        soft_mode_production_ready: bool = False,
) -> dict:
    """Score evidence; production_ready stays false if soft-mode claims ready."""
    ev = dict(evidence or {})
    missing = [sid for sid in REQUIRED if ev.get(sid) is not True]
    # Soft-mode production_ready from caller is refused.
    refused = bool(soft_mode_production_ready)
    complete = len(missing) == 0 and not refused
    return {
        "ok": complete,
        "complete": complete,
        "production_ready": False,
        "missing_evidence": missing,
        "soft_mode_production_claim_refused": refused,
        "note": (
            "Even when complete, production_ready stays false — owner "
            "activation and soft_mode rights review remain separate."
        ),
    }
