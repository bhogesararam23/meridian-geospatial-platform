"""API version negotiation planning for external SDKs (offline).

Wraps api_version helpers without inventing endpoints or hosted
sandboxes.
"""
from __future__ import annotations

from collections.abc import Sequence


def plan_api_version_negotiate(
        *,
        requested: str,
        supported: Sequence[str] | None = None,
) -> dict:
    """Plan which API version a client should use.

    Default supported set is ``v1`` only unless caller supplies more.
    """
    req = str(requested or "").strip().lower().lstrip("v")
    if req and not req.startswith("v"):
        req = f"v{req}"
    elif requested and str(requested).strip().lower().startswith("v"):
        req = str(requested).strip().lower()
    else:
        req = "v1"
    supported_list = [
        str(s).strip().lower() for s in (supported or ("v1",)) if str(s).strip()
    ]
    if not supported_list:
        supported_list = ["v1"]
    # Normalize to vN form
    norm = []
    for s in supported_list:
        ss = s if s.startswith("v") else f"v{s}"
        if ss not in norm:
            norm.append(ss)
    chosen = req if req in norm else norm[0]
    return {
        "ok": True,
        "requested": req,
        "supported": norm,
        "chosen": chosen,
        "exact_match": req in norm,
        "endpoints_invented": False,
        "sandbox_hosted": False,
        "note": (
            "API version negotiate plan only — does not invent endpoints "
            "or host sandboxes; pair with sdk apiVersion helpers."
        ),
    }
