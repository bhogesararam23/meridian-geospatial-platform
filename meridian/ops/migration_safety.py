"""Database migration safety checklist (plan + evidence scoring).

Does not run migrations. Requires explicit evidence for expand/contract
safety claims — presence of SQL files alone is insufficient.
"""
from __future__ import annotations

from typing import Mapping, Sequence


SAFETY_CHECKS = (
    "backup_or_pitr_point_recorded",
    "expand_phase_compatible",
    "no_destructive_drop_without_contract",
    "lock_budget_documented",
    "rollback_script_or_inverse_identified",
    "post_migrate_health_probe",
    "application_compatible_with_both_schemas",
)


def plan_migration_safety(
        *,
        migration_id: str,
        expand_contract: bool = True,
) -> dict:
    """Emit required safety checks for a migration id."""
    if not str(migration_id).strip():
        raise ValueError("migration_id required")
    checks = []
    for cid in SAFETY_CHECKS:
        required = True
        if cid == "expand_phase_compatible" and not expand_contract:
            required = False
        checks.append({"id": cid, "required": required, "status": "pending"})
    return {
        "ok": True,
        "migration_id": str(migration_id),
        "expand_contract": bool(expand_contract),
        "checks": checks,
        "safe_to_apply": False,
        "note": (
            "Migration safety plan only — never sets safe_to_apply without "
            "live evidence; SQL file presence alone is incomplete."
        ),
    }


def score_migration_evidence(plan: Mapping, evidence: Mapping) -> dict:
    """Score which safety checks have evidence (not invented)."""
    checks = plan.get("checks") or []
    ev = dict(evidence or {})
    scored = []
    missing = []
    for c in checks:
        if not isinstance(c, Mapping):
            continue
        cid = str(c.get("id") or "")
        has = cid in ev and ev[cid] not in (None, "", False)
        scored.append({"id": cid, "has_evidence": has,
                       "required": bool(c.get("required"))})
        if c.get("required") and not has:
            missing.append(cid)
    return {
        "ok": len(missing) == 0 and len(scored) > 0,
        "safe_to_apply": False,  # never auto-approve
        "evidence_complete": len(missing) == 0 and len(scored) > 0,
        "missing_evidence": missing,
        "checks": scored,
        "note": (
            "Evidence score only — owner approval still required; "
            "safe_to_apply stays false in this helper."
        ),
    }
