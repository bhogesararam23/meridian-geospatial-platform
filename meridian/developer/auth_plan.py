"""Client authentication planning for external Meridian SDKs.

Documents auth modes and evidence gates without inventing API keys,
tokens, or claiming a hosted IdP is live.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


AUTH_MODES = (
    {
        "id": "api_key_header",
        "transport": "HTTPS",
        "header": "Authorization",
        "scheme": "Bearer",
        "production_default": True,
        "note": "Gateway API key via Bearer token",
    },
    {
        "id": "api_key_query",
        "transport": "HTTPS",
        "query_param": "api_key",
        "production_default": False,
        "note": "Discouraged — query strings leak via logs/Referer",
    },
    {
        "id": "local_fixture",
        "transport": "none",
        "production_default": False,
        "note": "Offline SDK fixtures — no live credentials",
    },
)


REQUIRED_EVIDENCE = (
    "tls_verified",
    "key_rotation_documented",
    "rate_limit_bound",
    "audit_log_sink",
)


def inventory_auth_modes(*, include_discouraged: bool = True) -> dict:
    rows = []
    for m in AUTH_MODES:
        if not include_discouraged and not m.get("production_default"):
            if m["id"] != "local_fixture":
                continue
        rows.append(dict(m))
    return {
        "ok": True,
        "mode_count": len(rows),
        "modes": rows,
        "hosted_idp": False,
        "note": (
            "Auth mode inventory only — does not mint keys or claim a "
            "hosted identity provider."
        ),
    }


def plan_client_auth(
        *,
        mode_id: str = "api_key_header",
        scopes: Sequence[str] | None = None,
) -> dict:
    """Emit an auth integration checklist for SDK callers."""
    match = next((m for m in AUTH_MODES if m["id"] == mode_id), None)
    if match is None:
        return {
            "ok": False,
            "mode_id": mode_id,
            "reason": "unknown_mode",
            "executed": False,
        }
    scope_list = [str(s) for s in (scopes or ["search", "route"]) if str(s).strip()]
    steps = [
        {"id": "choose_mode", "status": "pending", "required": True},
        {"id": "provision_key_out_of_band", "status": "pending", "required": True},
        {"id": "configure_sdk_transport", "status": "pending", "required": True},
        {"id": "verify_tls", "status": "pending", "required": True},
        {"id": "bind_rate_limit", "status": "pending", "required": True},
        {"id": "smoke_authenticated_call", "status": "pending", "required": True},
    ]
    return {
        "ok": True,
        "mode": dict(match),
        "scopes": scope_list,
        "steps": steps,
        "required_evidence": list(REQUIRED_EVIDENCE),
        "credentials_invented": False,
        "executed": False,
        "complete": False,
        "note": (
            "Client auth plan only — keys must be provisioned out-of-band; "
            "does not invent credentials or enable anonymous production access."
        ),
    }


def score_auth_evidence(plan: Mapping, evidence: Mapping) -> dict:
    """Score whether auth plan evidence keys are present (not invented)."""
    ev = dict(evidence or {})
    missing = [k for k in REQUIRED_EVIDENCE if ev.get(k) in (None, "", False)]
    steps = plan.get("steps") or []
    step_hits = []
    for s in steps:
        if not isinstance(s, Mapping):
            continue
        sid = str(s.get("id") or "")
        # Map step ids loosely onto evidence where named.
        has = sid in ev and ev[sid] not in (None, "", False)
        step_hits.append({"id": sid, "has_evidence": has})
    return {
        "ok": len(missing) == 0,
        "complete": len(missing) == 0,
        "missing_evidence": missing,
        "steps": step_hits,
        "credentials_invented": False,
        "note": (
            "Evidence score only — config presence alone is not a live "
            "authenticated integration."
        ),
    }
