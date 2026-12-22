"""Developer-facing rate-limit integration planning.

Helps SDK consumers size client-side budgets against gateway defaults
without inventing quotas or enabling production reserve changes.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


DEFAULT_HINTS = (
    {
        "id": "search",
        "suggested_rps": 5,
        "burst": 10,
        "note": "Autocomplete + /v1/search combined client budget",
    },
    {
        "id": "route",
        "suggested_rps": 2,
        "burst": 4,
        "note": "Route / map-match client budget",
    },
    {
        "id": "tile",
        "suggested_rps": 20,
        "burst": 40,
        "note": "Tile fetch budget — CDN may absorb; still respect 429",
    },
)


def inventory_client_budgets() -> dict:
    return {
        "ok": True,
        "budgets": [dict(b) for b in DEFAULT_HINTS],
        "gateway_reserve_default": 1,
        "production_reserve_mutable": False,
        "note": (
            "Client budget hints only — does not change "
            "MERIDIAN_RATELIMIT_RESERVE (production default stays 1)."
        ),
    }


def plan_sdk_rate_limits(
        *,
        endpoints: Sequence[str] | None = None,
        multiply: float = 1.0,
) -> dict:
    """Plan per-endpoint client throttles for SDK wrappers."""
    if multiply <= 0:
        raise ValueError("multiply must be positive")
    wanted = {str(e).strip() for e in (endpoints or []) if str(e).strip()}
    rows = []
    for b in DEFAULT_HINTS:
        if wanted and b["id"] not in wanted:
            continue
        rows.append({
            "id": b["id"],
            "suggested_rps": float(b["suggested_rps"]) * float(multiply),
            "burst": max(1, int(round(float(b["burst"]) * float(multiply)))),
            "on_429": "backoff_retry_honor_retry_after",
            "note": b["note"],
        })
    return {
        "ok": True,
        "endpoint_count": len(rows),
        "endpoints": rows,
        "multiply": float(multiply),
        "gateway_reserve_default": 1,
        "executed": False,
        "note": (
            "SDK rate-limit plan only — does not configure gateway quotas "
            "or raise production MERIDIAN_RATELIMIT_RESERVE."
        ),
    }


def score_rate_limit_evidence(plan: Mapping, evidence: Mapping) -> dict:
    """Require observed 429 handling + budget docs before claiming ready."""
    required = ("client_budget_documented", "honors_retry_after", "429_observed_or_simulated")
    ev = dict(evidence or {})
    missing = [k for k in required if ev.get(k) in (None, "", False)]
    return {
        "ok": len(missing) == 0,
        "complete": len(missing) == 0,
        "missing_evidence": missing,
        "endpoint_count": plan.get("endpoint_count"),
        "note": (
            "Evidence score only — hints alone are not a verified "
            "client throttle integration."
        ),
    }
