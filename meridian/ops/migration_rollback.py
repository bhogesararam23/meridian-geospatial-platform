"""Database migration rollback planning with evidence scoring.

Complements migration_safety with an explicit down-migration checklist.
Does not execute SQL or claim rollback success from config alone.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


REQUIRED_STEPS = (
    "backup_verified",
    "down_script_present",
    "down_script_reviewed",
    "apply_down_in_staging",
    "verify_schema_hash",
    "smoke_critical_queries",
    "record_rollback_evidence",
)


def plan_migration_rollback(
        *,
        migration_id: str,
        target_revision: str,
        smoke_queries: Sequence[str] | None = None,
) -> dict:
    if not str(migration_id).strip():
        raise ValueError("migration_id required")
    if not str(target_revision).strip():
        raise ValueError("target_revision required")
    smoke = list(smoke_queries or ["SELECT 1"])
    steps = [{"id": s, "status": "pending", "required": True}
             for s in REQUIRED_STEPS]
    return {
        "ok": True,
        "migration_id": str(migration_id),
        "target_revision": str(target_revision),
        "smoke_queries": smoke,
        "steps": steps,
        "completed": False,
        "executed": False,
        "note": (
            "Migration rollback plan only — mark steps with live evidence; "
            "config presence alone is not a successful rollback."
        ),
    }


def score_migration_rollback(plan: Mapping, evidence: Mapping) -> dict:
    ev = dict(evidence or {})
    missing = []
    scored = []
    for s in plan.get("steps") or []:
        if not isinstance(s, Mapping):
            continue
        sid = str(s.get("id") or "")
        has = sid in ev and ev[sid] not in (None, "", False)
        scored.append({"id": sid, "has_evidence": has})
        if s.get("required") and not has:
            missing.append(sid)
    return {
        "ok": len(missing) == 0 and len(scored) > 0,
        "complete": len(missing) == 0 and len(scored) > 0,
        "missing_evidence": missing,
        "steps": scored,
        "note": (
            "Evidence score only — does not execute down migrations."
        ),
    }
