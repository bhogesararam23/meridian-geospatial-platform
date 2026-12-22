"""Local developer test-environment checklist (no Docker orchestration).

Plans which services/fixtures a contributor needs for offline SDK and
API smoke tests. Does not start containers or invent credentials.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


PROFILES = {
    "sdk_offline": (
        "python_sdk_fixtures",
        "typescript_sdk_fixtures",
        "mock_fetch_or_transport",
    ),
    "gateway_smoke": (
        "gateway_process",
        "api_key_dev",
        "health_endpoint",
        "metrics_endpoint",
    ),
    "search_pg": (
        "postgis_pilot_or_test",
        "search_index_generation",
        "gateway_or_direct_service",
    ),
    "routing_offline": (
        "mrgbin_or_package_fixture",
        "offline_router",
        "map_match_optional",
    ),
    "tile_browser": (
        "tileset_spool_or_cas_sample",
        "http_range_capable_server",
        "renderer_decode_bench_optional",
    ),
}


def plan_local_env(
        *,
        profile: str = "sdk_offline",
        extras: Sequence[str] | None = None,
) -> dict:
    """Emit a checklist for a named local development profile."""
    if profile not in PROFILES:
        raise ValueError(
            f"unknown profile {profile!r}; known={sorted(PROFILES)}")
    steps = [{"id": sid, "status": "pending", "required": True}
             for sid in PROFILES[profile]]
    for extra in extras or []:
        eid = str(extra).strip()
        if eid:
            steps.append({
                "id": eid, "status": "pending", "required": False})
    return {
        "ok": True,
        "profile": profile,
        "steps": steps,
        "step_count": len(steps),
        "complete": False,
        "note": (
            "Local env plan only — does not start Docker/PostGIS or create "
            "API keys; pair with GETTING_STARTED.md."
        ),
    }


def score_local_env(plan: Mapping, evidence: Mapping) -> dict:
    """Score checklist from ``{step_id: true}`` evidence."""
    ev = dict(evidence or {})
    missing = []
    rows = []
    for step in plan.get("steps") or []:
        sid = step.get("id")
        required = bool(step.get("required"))
        ok = ev.get(sid) is True
        if required and not ok:
            missing.append(sid)
        rows.append({"id": sid, "required": required, "ok": ok})
    return {
        "ok": len(missing) == 0,
        "complete": len(missing) == 0,
        "missing_steps": missing,
        "steps": rows,
        "note": "Evidence score only — does not probe running services.",
    }
