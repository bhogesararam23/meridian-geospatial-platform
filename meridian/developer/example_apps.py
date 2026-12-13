"""Example application catalogue for external developers.

Lists offline-runnable example paths without inventing demo credentials
or claiming hosted sandbox availability.
"""
from __future__ import annotations

from typing import Sequence


EXAMPLES = (
    {
        "id": "ts_search_route",
        "path": "sdks/typescript/examples/search-route.mjs",
        "runtime": "node",
        "requires": ("MERIDIAN_API_KEY", "gateway"),
        "offline_fixture": False,
        "contracts": ("gateway_v1_search", "gateway_v1_route"),
    },
    {
        "id": "python_sdk_fixtures",
        "path": "sdks/python/meridian_client/fixtures.py",
        "runtime": "python",
        "requires": (),
        "offline_fixture": True,
        "contracts": (),
    },
    {
        "id": "ts_sdk_fixtures",
        "path": "sdks/typescript/src/fixtures.ts",
        "runtime": "typescript",
        "requires": (),
        "offline_fixture": True,
        "contracts": (),
    },
    {
        "id": "getting_started",
        "path": "docs/public/GETTING_STARTED.md",
        "runtime": "docs",
        "requires": (),
        "offline_fixture": True,
        "contracts": (),
    },
    {
        "id": "api_contract_inventory",
        "path": "meridian/developer/api_contract.py",
        "runtime": "python",
        "requires": (),
        "offline_fixture": True,
        "contracts": ("gateway_health",),
    },
)


def list_example_apps(*, offline_only: bool = False) -> dict:
    rows = []
    for ex in EXAMPLES:
        if offline_only and not ex.get("offline_fixture"):
            continue
        rows.append(dict(ex))
    return {
        "ok": True,
        "example_count": len(rows),
        "examples": rows,
        "hosted_sandbox": False,
        "note": (
            "Example catalogue only — does not start gateways or invent "
            "API keys; hosted_sandbox stays false."
        ),
    }
