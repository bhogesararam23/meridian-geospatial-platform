"""Federated entity-resolution planning (offline, no DB).

Selects regional generations that may contribute candidates for an
entity resolve without inventing membership or merge results.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .query_plan import plan_search_regions


def plan_entity_federation(
        *,
        entity_hint: Mapping,
        available_regions: Sequence[Mapping],
        max_regions: int = 16,
) -> dict:
    """Plan which regional indexes to probe for entity resolution.

    ``entity_hint`` may include ``countries``, ``bbox``, and/or ``name``.
    Membership is never invented — undeclared regional countries skip
    country filters as in ``plan_search_regions``.
    """
    if not isinstance(entity_hint, Mapping):
        raise ValueError("entity_hint must be a mapping")
    name = str(entity_hint.get("name") or entity_hint.get("query") or "").strip()
    countries = entity_hint.get("countries")
    bbox = entity_hint.get("bbox")
    fed = plan_search_regions(
        available_regions=available_regions,
        countries=countries if isinstance(countries, (list, tuple)) else None,
        bbox=bbox if isinstance(bbox, (list, tuple)) else None,
        max_regions=max_regions,
    )
    return {
        "ok": bool(fed.get("ok")),
        "name_hint": name or None,
        "selected": fed.get("selected") or [],
        "selected_count": fed.get("selected_count") or 0,
        "skipped": fed.get("skipped") or [],
        "truncated": bool(fed.get("truncated")),
        "membership_invented": False,
        "merge_invented": False,
        "executed": False,
        "note": (
            "Entity federation plan only — does not resolve or merge "
            "entities; pair with entity_resolution offline helpers."
        ),
    }
