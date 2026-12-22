"""SDK smoke matrix planning for Python and TypeScript clients.

Plans fixture-backed smoke rows without inventing live API results or
raising MERIDIAN_RATELIMIT_RESERVE.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .fixture_pack import inventory_fixture_pack
from .api_contract import inventory_api_contracts


def plan_sdk_smoke_matrix(
        *,
        fixtures: Sequence[Mapping],
        sdks: Sequence[str] | None = None,
        api_version: str = "v1",
) -> dict:
    """Build a cross-SDK smoke matrix from fixtures + contract inventory."""
    wanted = [str(s).strip().lower() for s in (sdks or ("python", "typescript"))]
    inv = inventory_fixture_pack(fixtures, api_version=api_version)
    contracts = inventory_api_contracts()
    rows = []
    for sdk in wanted:
        for fix in inv.get("fixtures") or []:
            rows.append({
                "sdk": sdk,
                "fixture_id": fix.get("fixture_id"),
                "path": fix.get("path"),
                "method": fix.get("method"),
                "executed": False,
                "passed": None,
            })
    return {
        "ok": True,
        "api_version": str(api_version),
        "sdks": wanted,
        "fixture_inventory": inv,
        "contracts": contracts,
        "rows": rows,
        "row_count": len(rows),
        "executed": False,
        "results_invented": False,
        "reserve_raised": False,
        "note": (
            "SDK smoke matrix plan only — does not invent live API results "
            "or raise MERIDIAN_RATELIMIT_RESERVE; pair with isolated SDK "
            "smokes (avoid full test_python_sdk when PG hangs)."
        ),
    }
