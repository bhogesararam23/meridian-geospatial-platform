"""SDK rate-limit smoke planning without raising reserve (offline).

Plans smoke rows that exercise rate-limit helpers. Never raises
MERIDIAN_RATELIMIT_RESERVE above 1.
"""
from __future__ import annotations

from collections.abc import Sequence

from .rate_limit_plan import plan_sdk_rate_limits


def plan_rate_limit_smoke(
        *,
        endpoints: Sequence[str] | None = None,
        multiply: float = 1.0,
) -> dict:
    """Plan rate-limit smoke checks for SDK wrappers."""
    plan = plan_sdk_rate_limits(endpoints=endpoints, multiply=multiply)
    rows = []
    for ep in plan.get("endpoints") or []:
        rows.append({
            "id": ep.get("id"),
            "suggested_rps": ep.get("suggested_rps"),
            "reserve_under_test": 1,
            "executed": False,
            "passed": None,
        })
    return {
        "ok": True,
        "plan": plan,
        "rows": rows,
        "row_count": len(rows),
        "reserve_default": 1,
        "reserve_raised": False,
        "executed": False,
        "note": (
            "Rate-limit smoke plan only — MERIDIAN_RATELIMIT_RESERVE "
            "stays 1; does not invent live throttle outcomes."
        ),
    }
