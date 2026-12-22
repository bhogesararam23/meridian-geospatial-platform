"""Administrative hierarchy federation planning (offline, no DB).

Selects regional generations that cover caller-supplied admin codes
without inventing membership or translations.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .query_plan import plan_search_regions


def plan_admin_federation(
        *,
        admin_codes: Sequence[str],
        available_regions: Sequence[Mapping],
        max_regions: int = 32,
) -> dict:
    """Plan federation for administrative place lookup.

    ``admin_codes`` are treated as ISO-3166-1 alpha-2 country codes when
    length 2; longer codes are recorded as hints only (not invented
    hierarchy membership).
    """
    countries = []
    hints = []
    for raw in admin_codes:
        code = str(raw or "").strip().upper()
        if not code:
            continue
        if len(code) == 2 and code.isalpha():
            countries.append(code)
        else:
            hints.append(code)
    fed = plan_search_regions(
        available_regions=available_regions,
        countries=countries or None,
        max_regions=max_regions,
    )
    return {
        "ok": bool(fed.get("ok")),
        "countries": countries,
        "admin_hints": hints,
        "selected": fed.get("selected") or [],
        "selected_count": fed.get("selected_count") or 0,
        "skipped": fed.get("skipped") or [],
        "truncated": bool(fed.get("truncated")),
        "membership_invented": False,
        "translations_invented": False,
        "executed": False,
        "note": (
            "Admin federation plan only — does not invent hierarchy "
            "membership or translations; pair with admin_hierarchy helpers."
        ),
    }
