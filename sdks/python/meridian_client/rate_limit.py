"""Client-side rate-limit budget helpers for the Python SDK.

Does not raise gateway MERIDIAN_RATELIMIT_RESERVE (production default stays 1).
"""
from __future__ import annotations

from typing import Sequence


_DEFAULTS = (
    {
        "id": "search",
        "suggested_rps": 5.0,
        "burst": 10,
        "on_429": "backoff_retry_honor_retry_after",
        "note": "Autocomplete + /v1/search combined client budget",
    },
    {
        "id": "route",
        "suggested_rps": 2.0,
        "burst": 4,
        "on_429": "backoff_retry_honor_retry_after",
        "note": "Route / map-match client budget",
    },
    {
        "id": "tile",
        "suggested_rps": 20.0,
        "burst": 40,
        "on_429": "backoff_retry_honor_retry_after",
        "note": "Tile fetch budget — still respect 429",
    },
)


def inventory_client_budgets() -> dict:
    return {
        "ok": True,
        "budgets": [dict(b) for b in _DEFAULTS],
        "gateway_reserve_default": 1,
        "production_reserve_mutable": False,
        "note": (
            "Client budget hints only — does not change "
            "MERIDIAN_RATELIMIT_RESERVE."
        ),
    }


def plan_sdk_rate_limits(
        *,
        endpoints: Sequence[str] | None = None,
        multiply: float = 1.0,
) -> dict:
    if multiply <= 0:
        raise ValueError("multiply must be positive")
    wanted = {str(e).strip() for e in (endpoints or []) if str(e).strip()}
    rows = []
    for b in _DEFAULTS:
        if wanted and b["id"] not in wanted:
            continue
        rows.append({
            **b,
            "suggested_rps": float(b["suggested_rps"]) * float(multiply),
            "burst": max(1, int(round(float(b["burst"]) * float(multiply)))),
        })
    return {
        "ok": True,
        "endpoint_count": len(rows),
        "endpoints": rows,
        "multiply": float(multiply),
        "gateway_reserve_default": 1,
        "executed": False,
        "note": (
            "SDK rate-limit plan only — does not configure gateway quotas."
        ),
    }
