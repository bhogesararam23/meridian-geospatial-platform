"""Federated autocomplete query planning (offline, no DB).

Selects regional generations for prefix autocomplete without loading a
global index or inventing translations / membership.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .query_plan import plan_search_regions


def plan_autocomplete_regions(
        *,
        prefix: str,
        available_regions: Sequence[Mapping],
        countries: Sequence[str] | None = None,
        bbox: Sequence[float] | None = None,
        max_regions: int = 16,
        min_prefix_len: int = 2,
) -> dict:
    """Plan federated autocomplete fan-out for a caller-supplied prefix."""
    q = str(prefix or "").strip()
    if len(q) < int(min_prefix_len):
        return {
            "ok": False,
            "reason": "prefix_too_short",
            "prefix": q,
            "min_prefix_len": int(min_prefix_len),
            "selected": [],
            "selected_count": 0,
            "executed": False,
            "note": (
                "Autocomplete plan refused short prefix — does not invent "
                "completions."
            ),
        }
    fed = plan_search_regions(
        available_regions=available_regions,
        countries=countries,
        bbox=bbox,
        max_regions=max_regions,
    )
    return {
        "ok": bool(fed.get("ok")),
        "prefix": q,
        "prefix_len": len(q),
        "selected": fed.get("selected") or [],
        "selected_count": fed.get("selected_count") or 0,
        "skipped": fed.get("skipped") or [],
        "truncated": bool(fed.get("truncated")),
        "countries_filter": fed.get("countries_filter"),
        "bbox_filter": fed.get("bbox_filter"),
        "executed": False,
        "translations_invented": False,
        "note": (
            "Autocomplete federation plan only — does not query PostGIS or "
            "invent multilingual aliases; pair with autocomplete_eval fixtures."
        ),
    }
