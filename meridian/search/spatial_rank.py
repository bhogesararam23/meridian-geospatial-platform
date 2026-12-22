"""Spatial ranking helpers for search (offline, no DB).

Combines caller-supplied textual scores with distance/population soft
factors. Does not invent coordinates or claim live relevance.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6_371_000.0  # search R; ADR-0017 proposed
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2)
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def rank_with_spatial(
        *,
        candidates: Sequence[Mapping],
        query_lon: float | None = None,
        query_lat: float | None = None,
        text_weight: float = 0.7,
        spatial_weight: float = 0.2,
        population_weight: float = 0.1,
        max_distance_m: float = 100_000.0,
        limit: int = 20,
) -> dict:
    """Re-rank candidates with optional spatial and population soft factors.

    Each candidate: ``entity_id``, ``score`` (text), optional ``lon``/``lat``,
    optional ``population``. Weights must be non-negative; zeros disable
    a factor. Missing coords skip spatial for that row.
    """
    if limit < 1:
        raise ValueError("limit must be >= 1")
    for w in (text_weight, spatial_weight, population_weight):
        if w < 0:
            raise ValueError("weights must be non-negative")
    wsum = text_weight + spatial_weight + population_weight
    if wsum <= 0:
        raise ValueError("at least one positive weight required")
    tw, sw, pw = text_weight / wsum, spatial_weight / wsum, population_weight / wsum

    pops = []
    for c in candidates:
        if not isinstance(c, Mapping):
            continue
        try:
            pops.append(float(c.get("population") or 0))
        except (TypeError, ValueError):
            pops.append(0.0)
    max_pop = max(pops) if pops else 0.0

    ranked: list[dict[str, Any]] = []
    for c in candidates:
        if not isinstance(c, Mapping):
            continue
        eid = str(c.get("entity_id") or c.get("id") or "").strip()
        if not eid:
            continue
        try:
            text = float(c.get("score") or 0.0)
        except (TypeError, ValueError):
            text = 0.0
        spatial = None
        dist = None
        lon = c.get("lon", c.get("longitude"))
        lat = c.get("lat", c.get("latitude"))
        if (query_lon is not None and query_lat is not None
                and lon is not None and lat is not None
                and max_distance_m > 0):
            dist = _haversine_m(
                float(query_lon), float(query_lat), float(lon), float(lat))
            spatial = max(0.0, 1.0 - dist / float(max_distance_m))
        try:
            pop = float(c.get("population") or 0)
        except (TypeError, ValueError):
            pop = 0.0
        pop_s = (pop / max_pop) if max_pop > 0 else 0.0
        # If spatial missing, redistribute its weight to text.
        if spatial is None:
            local_tw = tw + sw
            local_sw = 0.0
            spatial_v = 0.0
        else:
            local_tw, local_sw, spatial_v = tw, sw, spatial
        final = local_tw * text + local_sw * spatial_v + pw * pop_s
        ranked.append({
            "entity_id": eid,
            "name": c.get("name"),
            "text_score": round(text, 6),
            "spatial_score": None if spatial is None else round(spatial, 6),
            "population_score": round(pop_s, 6),
            "distance_m": None if dist is None else round(dist, 3),
            "score": round(final, 6),
        })
    ranked.sort(key=lambda r: (-r["score"], r["entity_id"]))
    return {
        "ok": True,
        "match_count": min(limit, len(ranked)),
        "matches": ranked[:limit],
        "weights": {
            "text": tw, "spatial": sw, "population": pw,
        },
        "note": (
            "Offline spatial re-rank only — does not query indexes; "
            "missing coordinates skip spatial for that candidate."
        ),
    }
