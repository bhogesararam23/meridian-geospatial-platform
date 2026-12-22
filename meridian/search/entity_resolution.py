"""Entity-resolution planning for search (fixture / offline).

Ranks caller-supplied candidate records against a query name and optional
location without inventing entities or asserting merges.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence


def _norm_name(text: str) -> str:
    return " ".join(str(text or "").lower().split())


def _name_score(query: str, candidate: str) -> float:
    q = _norm_name(query)
    c = _norm_name(candidate)
    if not q or not c:
        return 0.0
    if q == c:
        return 1.0
    if c.startswith(q) or q.startswith(c):
        return 0.85
    q_toks = set(q.split())
    c_toks = set(c.split())
    if not q_toks or not c_toks:
        return 0.0
    inter = len(q_toks & c_toks)
    union = len(q_toks | c_toks)
    return inter / union if union else 0.0


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Great-circle metres using search R≈6371 km (ADR-0017 proposed)."""
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2)
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def score_candidate(
        *,
        query_name: str,
        candidate: Mapping,
        query_lon: float | None = None,
        query_lat: float | None = None,
        max_distance_m: float = 50_000.0,
) -> dict:
    """Score one candidate; never invents missing coordinates or names."""
    name = str(candidate.get("name") or candidate.get("primary_name") or "")
    eid = str(candidate.get("entity_id") or candidate.get("id") or "")
    ns = _name_score(query_name, name)
    dist = None
    spatial = None
    lon = candidate.get("lon", candidate.get("longitude"))
    lat = candidate.get("lat", candidate.get("latitude"))
    if (query_lon is not None and query_lat is not None
            and lon is not None and lat is not None):
        dist = _haversine_m(
            float(query_lon), float(query_lat), float(lon), float(lat))
        if max_distance_m <= 0:
            spatial = 0.0
        else:
            spatial = max(0.0, 1.0 - (dist / float(max_distance_m)))
    # Name dominates; spatial is a soft boost when present.
    if spatial is None:
        score = ns
    else:
        score = 0.7 * ns + 0.3 * spatial
    return {
        "entity_id": eid or None,
        "name": name or None,
        "name_score": round(ns, 6),
        "distance_m": None if dist is None else round(dist, 3),
        "spatial_score": None if spatial is None else round(spatial, 6),
        "score": round(score, 6),
    }


def resolve_entities(
        *,
        query_name: str,
        candidates: Sequence[Mapping],
        query_lon: float | None = None,
        query_lat: float | None = None,
        max_distance_m: float = 50_000.0,
        limit: int = 10,
        min_score: float = 0.15,
) -> dict:
    """Rank candidates for a query; does not merge or write canonical state."""
    if not str(query_name).strip():
        raise ValueError("query_name required")
    if limit <= 0:
        raise ValueError("limit must be positive")
    scored = [
        score_candidate(
            query_name=query_name,
            candidate=c,
            query_lon=query_lon,
            query_lat=query_lat,
            max_distance_m=max_distance_m,
        )
        for c in candidates
    ]
    scored.sort(key=lambda r: (-r["score"], r.get("name") or ""))
    kept = [r for r in scored if r["score"] >= min_score][:limit]
    top = kept[0] if kept else None
    ambiguous = (
        len(kept) >= 2
        and top is not None
        and (kept[1]["score"] >= top["score"] - 0.05)
    )
    return {
        "ok": True,
        "query_name": str(query_name).strip(),
        "candidate_count": len(scored),
        "matches": kept,
        "match_count": len(kept),
        "top": top,
        "ambiguous": ambiguous,
        "merged": False,
        "note": (
            "Offline entity-resolution ranking only — does not merge "
            "entities or invent candidates; caller supplies the pool."
        ),
    }
