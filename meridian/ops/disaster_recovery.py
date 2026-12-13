"""Disaster recovery (DR) planning across regions / archives.

Coordinates deploy, migration, and storage recovery checklists into one
DR runbook plan. Does not execute failover.
"""
from __future__ import annotations

from typing import Mapping

from .deploy_plan import plan_graceful_deploy, score_deploy_evidence
from .migration_safety import plan_migration_safety, score_migration_evidence
from .storage_recovery import plan_storage_recovery, score_storage_recovery


def plan_disaster_recovery(
        *,
        incident_id: str,
        primary_archive: str,
        standby_release_id: str,
        failed_release_id: str,
        migration_id: str | None = None,
) -> dict:
    """Compose DR sub-plans for an incident."""
    if not str(incident_id).strip():
        raise ValueError("incident_id required")
    deploy = plan_graceful_deploy(
        release_id=standby_release_id,
        rollback_release_id=failed_release_id,
    )
    storage = plan_storage_recovery(
        archive_root=primary_archive, reason=f"dr:{incident_id}")
    migration = None
    if migration_id:
        migration = plan_migration_safety(migration_id=migration_id)
    return {
        "ok": True,
        "incident_id": str(incident_id),
        "deploy": deploy,
        "storage": storage,
        "migration": migration,
        "dr_complete": False,
        "note": (
            "DR composition only — execute sub-plans with live evidence; "
            "never mark dr_complete without owner confirmation."
        ),
    }


def score_disaster_recovery(plan: Mapping, evidence: Mapping) -> dict:
    """Score nested DR evidence maps: deploy / storage / migration."""
    ev = dict(evidence or {})
    parts = {}
    missing = []
    if plan.get("deploy"):
        parts["deploy"] = score_deploy_evidence(
            plan["deploy"], ev.get("deploy") or {})
        if not parts["deploy"].get("complete"):
            missing.append("deploy")
    if plan.get("storage"):
        parts["storage"] = score_storage_recovery(
            plan["storage"], ev.get("storage") or {})
        if not parts["storage"].get("evidence_complete"):
            missing.append("storage")
    if plan.get("migration"):
        parts["migration"] = score_migration_evidence(
            plan["migration"], ev.get("migration") or {})
        if not parts["migration"].get("evidence_complete"):
            missing.append("migration")
    return {
        "ok": len(missing) == 0 and bool(parts),
        "evidence_complete": len(missing) == 0 and bool(parts),
        "dr_complete": False,
        "missing_sections": missing,
        "sections": parts,
        "note": (
            "DR evidence score only — dr_complete stays false; owner must "
            "confirm live failover/restore."
        ),
    }
