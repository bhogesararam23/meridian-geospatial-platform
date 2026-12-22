"""Source-release → browser-render verification chain (planning).

Composes existing planners into an ordered checklist from release pin
through CAS, HTTP Range, client cache, and decode fingerprint. Does not
activate tilesets or claim browser screenshots.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


CHAIN_STEPS = (
    "release_manifest_pinned",
    "regional_encode_plan",
    "multires_pyramid_plan",
    "regional_publication_plan",
    "cas_digests_present",
    "metadata_validate",
    "http_range_plan",
    "cdn_invalidate_plan",
    "client_cache_residency",
    "decode_fingerprint",
    "browser_smoke_optional",
)


def plan_verify_chain(
        *,
        release_id: str,
        tileset_id: str,
        sample_digests: Sequence[str] | None = None,
        sample_xyz: Sequence[str] | None = None,
        include_multires: bool = True,
) -> dict:
    """Emit an ordered verification chain for a tileset publication."""
    if not str(release_id).strip():
        raise ValueError("release_id required")
    if not str(tileset_id).strip():
        raise ValueError("tileset_id required")
    digests = [str(d).removeprefix("sha256:").strip()
               for d in (sample_digests or []) if str(d).strip()]
    xyz = [str(p).strip().lstrip("/") for p in (sample_xyz or []) if str(p).strip()]
    steps = []
    for name in CHAIN_STEPS:
        if name == "multires_pyramid_plan" and not include_multires:
            continue
        required = name not in (
            "browser_smoke_optional",
            "multires_pyramid_plan",
            "regional_publication_plan",
        )
        steps.append({
            "id": name,
            "status": "pending",
            "required": required,
        })
    return {
        "ok": True,
        "release_id": str(release_id),
        "tileset_id": str(tileset_id),
        "sample_digests": digests,
        "sample_xyz": xyz,
        "include_multires": bool(include_multires),
        "steps": steps,
        "activatable": False,
        "complete": False,
        "note": (
            "Verification chain plan only — execute each step with live "
            "evidence; never activates tilesets; browser_smoke and multires "
            "pyramid steps are optional."
        ),
    }


def score_verify_chain(plan: Mapping, evidence: Mapping) -> dict:
    """Score chain steps from caller evidence ``{step_id: true}``."""
    ev = dict(evidence or {})
    missing = []
    scored = []
    for step in plan.get("steps") or []:
        sid = step.get("id")
        required = bool(step.get("required"))
        ok = ev.get(sid) is True
        if required and not ok:
            missing.append(sid)
        scored.append({
            "id": sid,
            "required": required,
            "ok": ok,
        })
    return {
        "ok": len(missing) == 0,
        "complete": len(missing) == 0,
        "activatable": False,
        "missing_steps": missing,
        "steps": scored,
        "note": (
            "Evidence score only — activatable stays false; owner must "
            "approve any tileset activation separately."
        ),
    }
