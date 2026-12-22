"""Graceful deployment / rollback planning (evidence-oriented).

Builds a checklist for drain→swap→verify→rollback without claiming a
deploy succeeded. Pair with ``ops.recovery_evidence`` for live proof.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


REQUIRED_STEPS = (
    "health_green_before",
    "drain_new_traffic",
    "wait_inflight_zero",
    "swap_artifact_or_release",
    "health_green_after",
    "smoke_critical_paths",
    "rollback_artifact_identified",
)


def plan_graceful_deploy(
        *,
        release_id: str,
        rollback_release_id: str,
        smoke_paths: Sequence[str] | None = None,
        drain_timeout_s: float = 60.0,
) -> dict:
    """Emit an ordered deploy plan with explicit rollback target."""
    if not str(release_id).strip():
        raise ValueError("release_id required")
    if not str(rollback_release_id).strip():
        raise ValueError("rollback_release_id required")
    if release_id == rollback_release_id:
        raise ValueError("rollback_release_id must differ from release_id")
    if drain_timeout_s <= 0:
        raise ValueError("drain_timeout_s must be positive")
    smoke = list(smoke_paths or ["/health", "/metrics"])
    steps = []
    for name in REQUIRED_STEPS:
        steps.append({
            "id": name,
            "status": "pending",
            "required": True,
        })
    return {
        "ok": True,
        "release_id": str(release_id),
        "rollback_release_id": str(rollback_release_id),
        "drain_timeout_s": float(drain_timeout_s),
        "smoke_paths": smoke,
        "steps": steps,
        "completed": False,
        "note": (
            "Deploy plan only — mark steps complete with live evidence; "
            "config presence alone is not a successful deploy."
        ),
    }


def score_deploy_evidence(plan: Mapping, evidence: Mapping) -> dict:
    """Score which plan steps have evidence keys present (not invented)."""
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
            "Evidence score only — does not execute deploy/rollback; "
            "false complete claims without live probes are refused."
        ),
    }
