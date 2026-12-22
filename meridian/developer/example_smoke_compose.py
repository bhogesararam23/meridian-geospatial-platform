"""Compose example-app catalogue with SDK smoke matrix planning.

Does not start gateways, invent API keys, or raise rate-limit reserve.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .example_apps import list_example_apps
from .sdk_smoke_matrix import plan_sdk_smoke_matrix


def compose_example_smoke(
        *,
        fixtures: Sequence[Mapping],
        sdks: Sequence[str] | None = None,
        api_version: str = "v1",
        offline_only: bool = True,
) -> dict:
    """Fold offline example inventory with fixture-backed SDK smoke rows."""
    examples = list_example_apps(offline_only=offline_only)
    smoke = plan_sdk_smoke_matrix(
        fixtures=fixtures,
        sdks=sdks,
        api_version=api_version,
    )
    return {
        "ok": True,
        "examples": examples,
        "smoke": smoke,
        "executed": False,
        "results_invented": False,
        "hosted_sandbox": False,
        "reserve_raised": False,
        "note": (
            "Example smoke compose only — does not start gateways, invent "
            "API keys, or raise MERIDIAN_RATELIMIT_RESERVE."
        ),
    }
