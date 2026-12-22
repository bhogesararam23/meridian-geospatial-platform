"""TLS handshake drill planning with evidence scoring (offline).

Composes tls_plan with recovery_evidence without claiming handshake
success from config alone.
"""
from __future__ import annotations

from collections.abc import Sequence

from .tls_plan import plan_tls_deployment
from .recovery_evidence import evaluate_tls_evidence


def plan_tls_handshake_drill(
        *,
        endpoint: str,
        evidence_path: str | None = None,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Plan a TLS handshake drill and score optional evidence file."""
    plan = plan_tls_deployment(endpoint=endpoint)
    scored = evaluate_tls_evidence(evidence_path)
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    return {
        "ok": True,
        "endpoint": str(endpoint).strip(),
        "plan": plan,
        "evidence": scored,
        "evidence_refs": refs,
        "drill_complete": bool(scored.get("complete")),
        "executed": False,
        "config_alone_insufficient": True,
        "note": (
            "TLS handshake drill plan only — config/lockfiles alone are "
            "not completion; require live handshake evidence file with "
            "outcome=passed."
        ),
    }
