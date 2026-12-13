"""Backup and PITR planning checklist (evidence-gated).

Plans backup/WAL/PITR drill steps. Does not run pg_basebackup or claim
PITR complete without ``ops.recovery_evidence`` artifacts.
"""
from __future__ import annotations

from typing import Mapping, Sequence


STEPS = (
    "base_backup_scheduled",
    "wal_archiving_verified",
    "restore_target_identified",
    "pitr_drill_executed",
    "application_smoke_after_restore",
    "evidence_file_recorded",
)


def plan_backup_pitr(
        *,
        cluster_id: str,
        retention_days: int = 7,
) -> dict:
    if not str(cluster_id).strip():
        raise ValueError("cluster_id required")
    if retention_days < 1:
        raise ValueError("retention_days must be >= 1")
    return {
        "ok": True,
        "cluster_id": str(cluster_id),
        "retention_days": int(retention_days),
        "steps": [
            {"id": sid, "status": "pending", "required": True}
            for sid in STEPS
        ],
        "complete": False,
        "note": (
            "Backup/PITR plan only — config presence ≠ complete; require "
            "ops.recovery_evidence PITR drill with outcome=passed."
        ),
    }


def score_backup_pitr(plan: Mapping, evidence: Mapping) -> dict:
    ev = dict(evidence or {})
    missing = [s["id"] for s in plan.get("steps") or []
               if s.get("required") and ev.get(s["id"]) is not True]
    return {
        "ok": len(missing) == 0,
        "complete": len(missing) == 0,
        "missing_steps": missing,
        "note": (
            "Evidence score only — pair with evaluate_pitr_evidence for "
            "drill file structure."
        ),
    }
