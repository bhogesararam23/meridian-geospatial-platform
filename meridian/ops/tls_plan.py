"""TLS deployment planning checklist (evidence-gated).

Plans certificate/handshake steps. Does not terminate TLS or claim
complete without ``ops.recovery_evidence`` handshake artifacts.
"""
from __future__ import annotations

from collections.abc import Mapping


STEPS = (
    "certificate_provisioned",
    "private_key_secured",
    "listener_bound",
    "handshake_probe_executed",
    "evidence_file_recorded",
)


def plan_tls_deployment(*, endpoint: str) -> dict:
    if not str(endpoint).strip():
        raise ValueError("endpoint required")
    return {
        "ok": True,
        "endpoint": str(endpoint).strip(),
        "steps": [
            {"id": sid, "status": "pending", "required": True}
            for sid in STEPS
        ],
        "complete": False,
        "note": (
            "TLS plan only — config presence ≠ complete; require "
            "ops.recovery_evidence TLS handshake with outcome=passed."
        ),
    }


def score_tls_deployment(plan: Mapping, evidence: Mapping) -> dict:
    ev = dict(evidence or {})
    missing = [
        s["id"] for s in plan.get("steps") or []
        if s.get("required") and ev.get(s["id"]) is not True
    ]
    return {
        "ok": len(missing) == 0,
        "complete": len(missing) == 0,
        "missing_steps": missing,
        "note": (
            "Evidence score only — pair with evaluate_tls_evidence for "
            "handshake file structure."
        ),
    }
