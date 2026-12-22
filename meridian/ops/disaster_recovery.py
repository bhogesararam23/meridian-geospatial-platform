"""Disaster recovery (DR) planning across regions / archives.

Coordinates deploy, migration, and storage recovery checklists into one
DR runbook plan. Does not execute failover.
"""
from __future__ import annotations

from collections.abc import Mapping

from .backup_plan import plan_backup_pitr, score_backup_pitr
from .deploy_plan import plan_graceful_deploy, score_deploy_evidence
from .migration_rollback import (
    plan_migration_rollback,
    score_migration_rollback,
)
from .migration_safety import plan_migration_safety, score_migration_evidence
from .rollback_plan import plan_graceful_rollback, score_rollback_evidence
from .storage_recovery import plan_storage_recovery, score_storage_recovery
from .tls_plan import plan_tls_deployment, score_tls_deployment


def plan_disaster_recovery(
        *,
        incident_id: str,
        primary_archive: str,
        standby_release_id: str,
        failed_release_id: str,
        migration_id: str | None = None,
        cluster_id: str | None = None,
        tls_endpoint: str | None = None,
        include_rollback: bool = True,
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
    migration_rollback = None
    if migration_id:
        migration = plan_migration_safety(migration_id=migration_id)
        migration_rollback = plan_migration_rollback(
            migration_id=migration_id,
            target_revision=f"pre:{migration_id}",
        )
    backup = None
    if cluster_id:
        backup = plan_backup_pitr(cluster_id=cluster_id)
    tls = None
    if tls_endpoint:
        tls = plan_tls_deployment(endpoint=tls_endpoint)
    rollback = None
    if include_rollback:
        rollback = plan_graceful_rollback(
            failed_release_id=failed_release_id,
            rollback_release_id=standby_release_id,
            reason=f"dr:{incident_id}",
        )
    return {
        "ok": True,
        "incident_id": str(incident_id),
        "deploy": deploy,
        "rollback": rollback,
        "storage": storage,
        "migration": migration,
        "migration_rollback": migration_rollback,
        "backup": backup,
        "tls": tls,
        "dr_complete": False,
        "note": (
            "DR composition only — execute sub-plans with live evidence; "
            "never mark dr_complete without owner confirmation."
        ),
    }


def score_disaster_recovery(plan: Mapping, evidence: Mapping) -> dict:
    """Score nested DR evidence maps including optional rollback."""
    ev = dict(evidence or {})
    parts = {}
    missing = []
    if plan.get("deploy"):
        parts["deploy"] = score_deploy_evidence(
            plan["deploy"], ev.get("deploy") or {})
        if not parts["deploy"].get("complete"):
            missing.append("deploy")
    if plan.get("rollback"):
        parts["rollback"] = score_rollback_evidence(
            plan["rollback"], ev.get("rollback") or {})
        if not parts["rollback"].get("complete"):
            missing.append("rollback")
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
    if plan.get("migration_rollback"):
        parts["migration_rollback"] = score_migration_rollback(
            plan["migration_rollback"], ev.get("migration_rollback") or {})
        if not parts["migration_rollback"].get("complete"):
            missing.append("migration_rollback")
    if plan.get("backup"):
        parts["backup"] = score_backup_pitr(
            plan["backup"], ev.get("backup") or {})
        if not parts["backup"].get("complete"):
            missing.append("backup")
    if plan.get("tls"):
        parts["tls"] = score_tls_deployment(
            plan["tls"], ev.get("tls") or {})
        if not parts["tls"].get("complete"):
            missing.append("tls")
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
