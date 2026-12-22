"""Native engine batch execution planning (Python-side, no FFI invoke).

Plans ordered meridian-geo facade ops for batch jobs without inventing
results or adopting SIMD/C++ scaffolds.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .native_surface import ENGINE_GROUPS, inventory_engine_surface


PRODUCTION_OPS = {
    op
    for g in ENGINE_GROUPS
    if g.get("production_path")
    for op in (g.get("ops") or [])
}
RESEARCH_OPS = {
    op
    for g in ENGINE_GROUPS
    if not g.get("production_path")
    for op in (g.get("ops") or [])
}


def plan_engine_batch(
        ops: Sequence[str],
        *,
        allow_research: bool = False,
        max_ops: int = 64,
) -> dict:
    """Validate and order a batch of native engine op names."""
    if max_ops < 1:
        raise ValueError("max_ops must be >= 1")
    surface = inventory_engine_surface(include_research=True)
    accepted: list = []
    rejected: list = []
    truncated = False
    for raw in ops:
        if len(accepted) >= max_ops:
            truncated = True
            break
        name = str(raw).strip()
        if not name:
            rejected.append({"op": raw, "reason": "empty"})
            continue
        if name in PRODUCTION_OPS:
            accepted.append({
                "op": name,
                "production_path": True,
                "research_only": False,
            })
            continue
        if name in RESEARCH_OPS:
            if allow_research:
                accepted.append({
                    "op": name,
                    "production_path": False,
                    "research_only": True,
                })
            else:
                rejected.append({
                    "op": name,
                    "reason": "research_op_requires_allow_research",
                })
            continue
        rejected.append({"op": name, "reason": "unknown_op"})
    return {
        "ok": len(rejected) == 0 and len(accepted) > 0,
        "accepted": accepted,
        "accepted_count": len(accepted),
        "rejected": rejected,
        "rejected_count": len(rejected),
        "truncated": truncated,
        "allow_research": bool(allow_research),
        "simd_adopted": False,
        "cxx_scaffold": False,
        "executed": False,
        "surface_group_count": surface.get("group_count"),
        "note": (
            "Native batch plan only — does not invoke meridian-geo or adopt "
            "SIMD/C++ without measured refs; research ops stay opt-in."
        ),
    }


def score_batch_evidence(plan: Mapping, evidence: Mapping) -> dict:
    """Require per-op result digests before claiming batch complete."""
    ev = dict(evidence or {})
    missing = []
    for row in plan.get("accepted") or []:
        if not isinstance(row, Mapping):
            continue
        op = str(row.get("op") or "")
        key = f"op:{op}"
        if ev.get(key) in (None, "", False):
            missing.append(key)
    return {
        "ok": len(missing) == 0 and int(plan.get("accepted_count") or 0) > 0,
        "complete": len(missing) == 0 and int(plan.get("accepted_count") or 0) > 0,
        "missing_evidence": missing,
        "note": (
            "Evidence score only — does not invent native timings or "
            "enable production research routers."
        ),
    }
