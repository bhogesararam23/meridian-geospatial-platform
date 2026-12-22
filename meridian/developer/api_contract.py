"""Stable public API contract inventory for external developers.

Documents versioned surface areas without inventing endpoints or
claiming hosted sandbox availability.
"""
from __future__ import annotations

from collections.abc import Sequence


CONTRACTS = (
    {
        "id": "gateway_v1_search",
        "path": "/v1/search",
        "methods": ("GET",),
        "auth": "api_key_header",
        "stable": True,
        "sdk": ("python", "typescript"),
    },
    {
        "id": "gateway_v1_autocomplete",
        "path": "/v1/autocomplete",
        "methods": ("GET",),
        "auth": "api_key_header",
        "stable": True,
        "sdk": ("python", "typescript"),
    },
    {
        "id": "gateway_v1_route",
        "path": "/v1/route",
        "methods": ("POST",),
        "auth": "api_key_header",
        "stable": True,
        "sdk": ("python", "typescript"),
    },
    {
        "id": "gateway_v1_map_match",
        "path": "/v1/map-match",
        "methods": ("POST",),
        "auth": "api_key_header",
        "stable": True,
        "sdk": ("python", "typescript"),
    },
    {
        "id": "gateway_health",
        "path": "/health",
        "methods": ("GET",),
        "auth": "none",
        "stable": True,
        "sdk": ("python", "typescript"),
    },
    {
        "id": "gateway_metrics",
        "path": "/metrics",
        "methods": ("GET",),
        "auth": "none",
        "stable": True,
        "sdk": (),
    },
)


def inventory_api_contracts(
        *,
        stable_only: bool = True,
        sdk: str | None = None,
) -> dict:
    rows = []
    for c in CONTRACTS:
        if stable_only and not c.get("stable"):
            continue
        if sdk and sdk not in (c.get("sdk") or ()):
            continue
        rows.append(dict(c))
    return {
        "ok": True,
        "contract_count": len(rows),
        "contracts": rows,
        "api_major": 1,
        "hosted_sandbox": False,
        "note": (
            "API contract inventory only — does not invent endpoints or "
            "claim hosted sandbox availability; pair with SDK api_version."
        ),
    }


def plan_contract_smoke(
        contract_ids: Sequence[str] | None = None,
) -> dict:
    """Emit a smoke checklist for selected contracts."""
    want = {str(x) for x in (contract_ids or []) if str(x).strip()}
    steps = []
    for c in CONTRACTS:
        if want and c["id"] not in want:
            continue
        steps.append({
            "id": c["id"],
            "path": c["path"],
            "status": "pending",
            "required": True,
        })
    return {
        "ok": True,
        "step_count": len(steps),
        "steps": steps,
        "executed": False,
        "complete": False,
        "note": (
            "Contract smoke plan only — mark complete with live probes; "
            "fixtures alone are not a hosted integration."
        ),
    }
