"""Geographic query planning for federated place search (offline).

Selects regions for a bbox/point query without inventing place hits or
bypassing generation admission.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .query_plan import plan_search_regions
from .admin_federation import plan_admin_federation


def plan_geographic_query(
        *,
        available_regions: Sequence[Mapping],
        bbox: Sequence[float] | None = None,
        point: Sequence[float] | None = None,
        countries: Sequence[str] | None = None,
        admin_codes: Sequence[str] | None = None,
        max_regions: int = 32,
        languages: Sequence[str] | None = None,
) -> dict:
    """Plan which regional search indexes to query for a geographic request.

    Prefer country/admin federation when codes are supplied; otherwise
    fall back to ``plan_search_regions``. Never invents hits.
    """
    admin: dict | None = None
    if admin_codes:
        admin = plan_admin_federation(
            admin_codes=admin_codes,
            available_regions=available_regions,
            max_regions=max_regions,
        )
        selected = list(admin.get("selected") or [])
    else:
        # Expand a point into a degenerate bbox when no bbox supplied.
        use_bbox = bbox
        if use_bbox is None and point is not None:
            if len(point) != 2:
                raise ValueError("point must be lon,lat")
            lon, lat = float(point[0]), float(point[1])
            use_bbox = [lon, lat, lon, lat]
        fed = plan_search_regions(
            available_regions=available_regions,
            countries=countries,
            max_regions=max_regions,
            bbox=use_bbox,
        )
        selected = list(fed.get("selected") or [])
        admin = None
        # Keep fed details when no admin path
        region_plan: dict | None = fed

    if admin_codes:
        region_plan = admin

    langs = [str(lang).strip().lower() for lang in (languages or []) if str(lang).strip()]
    return {
        "ok": bool((region_plan or {}).get("ok", True)),
        "selected": selected,
        "selected_count": len(selected),
        "bbox": list(bbox) if bbox is not None else None,
        "point": list(point) if point is not None else None,
        "countries": [str(c).upper() for c in (countries or []) if str(c).strip()],
        "admin": admin,
        "languages": langs,
        "region_plan": region_plan,
        "executed": False,
        "hits_invented": False,
        "note": (
            "Geographic query plan only — does not invent place hits or "
            "query PostGIS; pair with relevance_eval / latency_eval."
        ),
    }
