"""Compose reverse-geocode and autocomplete federation plans.

Offline planning only — does not invent place membership or completions.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .autocomplete_plan import plan_autocomplete_regions
from .reverse_plan import plan_reverse_regions


def compose_reverse_autocomplete(
        *,
        lon: float,
        lat: float,
        prefix: str,
        available_regions: Sequence[Mapping],
        radius_m: float | None = None,
        countries: Sequence[str] | None = None,
        max_regions: int = 8,
) -> dict:
    """Plan reverse + autocomplete fan-out for the same regional catalogue."""
    reverse = plan_reverse_regions(
        lon=lon,
        lat=lat,
        available_regions=available_regions,
        max_regions=max_regions,
        radius_m=radius_m,
    )
    autocomplete = plan_autocomplete_regions(
        prefix=prefix,
        available_regions=available_regions,
        countries=countries,
        max_regions=max_regions,
    )
    return {
        "ok": bool(reverse.get("ok")) and bool(autocomplete.get("ok")),
        "reverse": reverse,
        "autocomplete": autocomplete,
        "executed": False,
        "places_invented": False,
        "note": (
            "Reverse + autocomplete compose only — does not invent place "
            "membership or completions; TTL/cache defaults unchanged."
        ),
    }
