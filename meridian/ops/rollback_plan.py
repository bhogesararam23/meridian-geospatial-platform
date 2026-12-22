"""Graceful rollback planning with evidence scoring.

Complements ``deploy_plan`` with an explicit rollback checklist. Does not
execute swaps or claim rollback success from config alone.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


REQUIRED_STEPS = (
    "confirm_failure_signal",
    "freeze_new_deploys",
    "identify_last_good_release",
    "drain_new_traffic",
    "swap_to_rollback_artifact",
    "health_green_after_rollback",
    "smoke_critical_paths",
    "record_incident_evidence",
)


def plan_graceful_rollback(
        *,
        failed_release_id: str,
        rollback_release_id: str,
        smoke_paths: Sequence[str] | None = None,
        reason: str | None = None,
) -> dict:
    """Emit an ordered rollback plan targeting a prior good release."""
    if not str(failed_release_id).strip():
        raise ValueError("failed_release_id required")
    if not str(rollback_release_id).strip():
        raise ValueError("rollback_release_id required")
    if failed_release_id == rollback_release_id:
        raise ValueError("rollback_release_id must differ from failed_release_id")
    smoke = list(smoke_paths or ["/health", "/metrics"])
    steps = [{"id": name, "status": "pending", "required": True}
             for name in REQUIRED_STEPS]
    return {
        "ok": True,
        "failed_release_id": str(failed_release_id),
        "rollback_release_id": str(rollback_release_id),
        "reason": reason,
        "smoke_paths": smoke,
        "steps": steps,
        "completed": False,
        "executed": False,
        "note": (
            "Rollback plan only — mark steps complete with live evidence; "
            "config presence alone is not a successful rollback."
        ),
    }


def score_rollback_evidence(plan: Mapping, evidence: Mapping) -> dict:
    """Score which rollback steps have evidence keys present."""
    steps = plan.get("steps") or []
    ev = dict(evidence or {})
    scored = []
    missing = []
    for s in steps:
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
            "Evidence score only — does not execute rollback; "
            "false complete claims without live probes are refused."
        ),
    }
