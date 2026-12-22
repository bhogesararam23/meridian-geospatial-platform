"""Failure-injection drill planning for distributed ops (no chaos mesh).

Plans which failure modes to exercise against acquire/gateway/CAS and
how to score evidence. Does not inject faults itself.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


KNOWN_MODES = (
    "worker_crash_mid_lease",
    "retry_budget_exhaust",
    "cancel_requested",
    "dead_letter_append",
    "gateway_drain_503",
    "cas_missing_digest",
    "quota_defer",
)


def plan_failure_drill(
        *,
        drill_id: str,
        modes: Sequence[str] | None = None,
        target_services: Sequence[str] | None = None,
) -> dict:
    if not str(drill_id).strip():
        raise ValueError("drill_id required")
    selected = []
    for m in (modes or KNOWN_MODES):
        name = str(m).strip()
        if name in KNOWN_MODES and name not in selected:
            selected.append(name)
    if not selected:
        raise ValueError("at least one known failure mode required")
    targets = [str(t).strip() for t in (target_services or [
        "acquire_worker", "gateway", "archive_cas"]) if str(t).strip()]
    steps = []
    for mode in selected:
        steps.append({
            "id": f"inject_{mode}",
            "mode": mode,
            "status": "pending",
            "required": True,
        })
        steps.append({
            "id": f"recover_{mode}",
            "mode": mode,
            "status": "pending",
            "required": True,
        })
    return {
        "ok": True,
        "drill_id": str(drill_id),
        "modes": selected,
        "target_services": targets,
        "steps": steps,
        "complete": False,
        "note": (
            "Failure drill plan only — pair with acquire.failure_inject / "
            "gateway drain; does not inject faults automatically."
        ),
    }


def score_failure_drill(plan: Mapping, evidence: Mapping) -> dict:
    """Score ``{step_id: true}`` evidence; complete only when all required pass."""
    ev = dict(evidence or {})
    missing = []
    rows = []
    for step in plan.get("steps") or []:
        sid = step.get("id")
        ok = ev.get(sid) is True
        if step.get("required") and not ok:
            missing.append(sid)
        rows.append({"id": sid, "ok": ok, "mode": step.get("mode")})
    return {
        "ok": len(missing) == 0 and bool(rows),
        "complete": len(missing) == 0 and bool(rows),
        "missing_steps": missing,
        "steps": rows,
        "note": (
            "Evidence score only — does not claim production resilience "
            "without owner-reviewed drill artifacts."
        ),
    }
