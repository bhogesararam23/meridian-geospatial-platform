"""Storage recovery drill composition (offline evidence scoring).

Composes ``storage_recovery`` with optional artifact integrity evidence
without claiming PITR/backup success from config alone.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .storage_recovery import plan_storage_recovery, score_storage_recovery
from .recovery_evidence import evaluate_artifact_integrity_evidence


def plan_storage_recovery_drill(
        *,
        archive_root: str,
        reason: str,
        evidence: Mapping | None = None,
        artifact_integrity_evidence_path: str | None = None,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Plan a storage recovery drill and score caller-supplied evidence."""
    plan = plan_storage_recovery(
        archive_root=archive_root,
        reason=reason,
    )
    scored = score_storage_recovery(plan, evidence or {})
    integrity = evaluate_artifact_integrity_evidence(
        artifact_integrity_evidence_path)
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    return {
        "ok": True,
        "archive_root": str(archive_root),
        "reason": str(reason)[:500],
        "plan": plan,
        "evidence_score": scored,
        "artifact_integrity": integrity,
        "evidence_refs": refs,
        "drill_complete": False,
        "executed": False,
        "pitr_claimed": False,
        "note": (
            "Storage recovery drill plan only — config presence is not "
            "completion; require live restore evidence for drill_complete."
        ),
    }
