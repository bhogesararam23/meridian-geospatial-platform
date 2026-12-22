"""Point-in-time recovery drill planning with evidence scoring (offline).

Composes backup_plan with recovery_evidence without claiming PITR
success from config alone.
"""
from __future__ import annotations

from collections.abc import Sequence

from .backup_plan import plan_backup_pitr
from .recovery_evidence import evaluate_pitr_evidence


def plan_pitr_drill(
        *,
        cluster_id: str,
        retention_days: int = 7,
        evidence_path: str | None = None,
        evidence_refs: Sequence[str] | None = None,
) -> dict:
    """Plan a PITR drill and score optional evidence file."""
    plan = plan_backup_pitr(
        cluster_id=cluster_id,
        retention_days=retention_days,
    )
    scored = evaluate_pitr_evidence(evidence_path)
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    return {
        "ok": True,
        "cluster_id": str(cluster_id),
        "plan": plan,
        "evidence": scored,
        "evidence_refs": refs,
        "drill_complete": bool(scored.get("complete")),
        "executed": False,
        "config_alone_insufficient": True,
        "pitr_claimed": False,
        "note": (
            "PITR drill plan only — config presence is not completion; "
            "require live restore evidence file with outcome=passed."
        ),
    }
