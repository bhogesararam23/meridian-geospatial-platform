"""Local developer test environment checklist (offline).

Composes local_env with fixture packs without inventing hosted sandboxes
or live API results.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .local_env import plan_local_env
from .fixture_pack import inventory_fixture_pack


def plan_local_test_env(
        *,
        fixtures: Sequence[Mapping] | None = None,
        profile: str = "sdk_offline",
        extras: Sequence[str] | None = None,
        api_version: str = "v1",
) -> dict:
    """Plan a local Meridian test environment for external developers."""
    env = plan_local_env(profile=profile, extras=extras)
    fixtures_inv = inventory_fixture_pack(
        fixtures or [],
        api_version=api_version,
    )
    return {
        "ok": True,
        "local_env": env,
        "fixtures": fixtures_inv,
        "api_version": str(api_version),
        "profile": str(profile),
        "sandbox_hosted": False,
        "results_invented": False,
        "executed": False,
        "note": (
            "Local test env plan only — does not host a public sandbox or "
            "invent live API results; prefer isolated SDK smokes."
        ),
    }
