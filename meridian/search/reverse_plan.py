"""Federated reverse-geocode planning (offline, no DB).

Selects regional index generations that can answer a lon/lat reverse
query without loading a global index or inventing place membership.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .query_plan import plan_search_regions


def plan_reverse_regions(
        *,
        lon: float,
        lat: float,
        available_regions: Sequence[Mapping],
        max_regions: int = 8,
        radius_m: float | None = None,
) -> dict:
    """Plan which regional generations to probe for reverse geocode.

    Uses a degenerate bbox at the query point (plus optional radius
    expansion in degrees, approximate) so existing federation filters apply.
    """
    if abs(float(lon)) > 180.0 or abs(float(lat)) > 90.0:
        raise ValueError("lon/lat out of range")
    pad = 0.0
    if radius_m is not None:
        if float(radius_m) < 0:
            raise ValueError("radius_m must be >= 0")
        # ~111_320 m per degree latitude; longitude scaled by cos(lat).
        pad_lat = float(radius_m) / 111_320.0
        import math
        cos_lat = max(0.2, abs(math.cos(math.radians(float(lat)))))
        pad_lon = float(radius_m) / (111_320.0 * cos_lat)
        pad = max(pad_lat, pad_lon)
    west = float(lon) - pad
    east = float(lon) + pad
    south = float(lat) - pad
    north = float(lat) + pad
    # Clamp to valid ranges without inventing wrap-around antimeridian logic.
    west = max(-180.0, west)
    east = min(180.0, east)
    south = max(-90.0, south)
    north = min(90.0, north)
    if west > east or south > north:
        raise ValueError("expanded bbox invalid")
    fed = plan_search_regions(
        available_regions=available_regions,
        bbox=[west, south, east, north],
        max_regions=max_regions,
    )
    return {
        "ok": bool(fed.get("ok")),
        "lon": float(lon),
        "lat": float(lat),
        "radius_m": float(radius_m) if radius_m is not None else None,
        "query_bbox": [west, south, east, north],
        "selected": fed.get("selected") or [],
        "selected_count": fed.get("selected_count") or 0,
        "skipped": fed.get("skipped") or [],
        "truncated": bool(fed.get("truncated")),
        "executed": False,
        "note": (
            "Reverse federation plan only — does not query PostGIS or invent "
            "place membership; callers must supply regional generation cards."
        ),
    }
