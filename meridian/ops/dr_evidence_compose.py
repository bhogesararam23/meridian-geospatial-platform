"""Compose disaster-recovery plans with recovery evidence scoring.

Never marks PITR/TLS complete without live drill files.
"""
from __future__ import annotations

from collections.abc import Mapping

from .disaster_recovery import plan_disaster_recovery, score_disaster_recovery
from .recovery_evidence import (
    evaluate_pitr_evidence,
    evaluate_tls_evidence,
)


def compose_dr_evidence(
        *,
        incident_id: str,
        primary_archive: str,
        standby_release_id: str,
        failed_release_id: str,
        migration_id: str | None = None,
        cluster_id: str | None = None,
        tls_endpoint: str | None = None,
        pitr_evidence_path: str | None = None,
        tls_evidence_path: str | None = None,
        evidence: Mapping | None = None,
) -> dict:
    """Plan DR then score caller/evidence paths without inventing passes."""
    plan = plan_disaster_recovery(
        incident_id=incident_id,
        primary_archive=primary_archive,
        standby_release_id=standby_release_id,
        failed_release_id=failed_release_id,
        migration_id=migration_id,
        cluster_id=cluster_id,
        tls_endpoint=tls_endpoint,
    )
    pitr = evaluate_pitr_evidence(pitr_evidence_path)
    tls = evaluate_tls_evidence(tls_evidence_path)
    scored = None
    if evidence is not None:
        scored = score_disaster_recovery(plan, evidence)
    return {
        "ok": True,
        "plan": plan,
        "pitr_evidence": pitr,
        "tls_evidence": tls,
        "scored": scored,
        "pitr_complete": bool(pitr.get("complete")),
        "tls_complete": bool(tls.get("complete")),
        "drill_complete": False if evidence is None else bool(
            (scored or {}).get("complete")),
        "executed": False,
        "note": (
            "DR evidence compose only — PITR/TLS complete stays false "
            "without live drill/handshake artifacts; never invents passes."
        ),
    }
