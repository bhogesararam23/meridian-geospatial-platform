"""Compose developer auth plans with rate-limit smoke checks.

Does not invent API keys or raise MERIDIAN_RATELIMIT_RESERVE.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .auth_plan import plan_client_auth, score_auth_evidence
from .rate_limit_smoke import plan_rate_limit_smoke


def compose_auth_rate(
        *,
        mode_id: str = "api_key_header",
        scopes: Sequence[str] | None = None,
        endpoints: Sequence[str] | None = None,
        auth_evidence: Mapping | None = None,
) -> dict:
    """Fold client auth checklist with rate-limit smoke planning."""
    auth = plan_client_auth(
        mode_id=mode_id,
        scopes=scopes,
    )
    scored = None
    if auth_evidence is not None:
        scored = score_auth_evidence(auth, auth_evidence)
    smoke = plan_rate_limit_smoke(endpoints=endpoints)
    return {
        "ok": bool(auth.get("ok")),
        "auth": auth,
        "auth_evidence": scored,
        "rate_limit_smoke": smoke,
        "keys_invented": False,
        "reserve_raised": False,
        "executed": False,
        "note": (
            "Auth + rate-limit compose only — does not invent API keys or "
            "raise MERIDIAN_RATELIMIT_RESERVE (default stays 1)."
        ),
    }
