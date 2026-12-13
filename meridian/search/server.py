"""Meridian Search & Geocoding API v1 (GEO-0007 / M5, Workstream L).

Self-hostable FastAPI service. Domain logic lives in meridian.search —
this module is transport only: validation, parameter binding, response
shaping, error mapping.

Run:  uvicorn meridian.search.server:app --port 8790
"""
from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ..db import connect
from .service import SearchService

MAX_Q = 300
MAX_LIMIT = 50

app = FastAPI(
    title="Meridian Search & Geocoding API",
    version="1.0.0",
    description="Independent gazetteer search, forward/reverse "
                "geocoding and autocomplete over Meridian's versioned "
                "canonical releases.",
)

# CORS: internal search service defaults to "*" for local/dev (ADR-0014:
# public CORS terminates at the gateway). Override for locked-down deploys:
# MERIDIAN_SEARCH_CORS_ORIGINS=https://app.example.com
_origins = os.environ.get("MERIDIAN_SEARCH_CORS_ORIGINS", "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _origins.split(",") if o.strip()],
    allow_methods=["GET"],
    allow_headers=["Content-Type"],
    max_age=600)


def _q(v: str | None) -> str:
    q = (v or "").strip()
    if not q:
        raise HTTPException(400, "missing required parameter 'q'")
    if len(q) > MAX_Q:
        raise HTTPException(400, f"query too long (max {MAX_Q} chars)")
    return q


def _limit(v: int) -> int:
    return max(1, min(int(v), MAX_LIMIT))


def _bbox(v: str | None):
    """Parse ``min_lon,min_lat,max_lon,max_lat``.

    Returns a list of 1–2 non-wrapping boxes. When ``min_lon > max_lon``
    the viewbox is treated as wrapping the antimeridian.
    """
    if not v:
        return None
    try:
        parts = [float(x) for x in v.split(",")]
    except ValueError:
        raise HTTPException(400, "bbox must be min_lon,min_lat,max_lon,max_lat")
    if len(parts) != 4:
        raise HTTPException(400, "bbox needs 4 values")
    mnx, mny, mxx, mxy = parts
    try:
        from .bboxutil import split_lonlat_bbox
        return split_lonlat_bbox(mnx, mny, mxx, mxy)
    except ValueError:
        raise HTTPException(400, "invalid bbox")


def _proximity(v: str | None):
    if not v:
        return None
    try:
        parts = [float(x) for x in v.split(",")]
    except ValueError:
        raise HTTPException(400, "proximity must be lon,lat")
    if len(parts) != 2 or not (-180 <= parts[0] <= 180 and
                               -90 <= parts[1] <= 90):
        raise HTTPException(400, "invalid proximity")
    return tuple(parts)


def _feature_types(v: str | None):
    if not v:
        return None
    allowed = {"country", "region", "locality", "neighbourhood", "poi",
               "natural", "water", "infrastructure", "address",
               "postal", "place", "street"}
    out = [t.strip() for t in v.split(",") if t.strip()]
    bad = [t for t in out if t not in allowed]
    if bad:
        raise HTTPException(400, f"unknown feature types: {bad}")
    return out


def _query_cache():
    """Optional in-process QueryCache when MERIDIAN_SEARCH_QUERY_CACHE_TTL>0."""
    try:
        ttl = float(os.environ.get("MERIDIAN_SEARCH_QUERY_CACHE_TTL", "0") or 0)
    except ValueError:
        ttl = 0.0
    if ttl <= 0:
        return None
    cache = getattr(app.state, "_meridian_query_cache", None)
    if cache is None:
        from .query_cache import QueryCache
        try:
            max_entries = int(
                os.environ.get("MERIDIAN_SEARCH_QUERY_CACHE_MAX", "256") or 256)
        except ValueError:
            max_entries = 256
        cache = QueryCache(max_entries=max(1, max_entries), default_ttl_s=ttl)
        app.state._meridian_query_cache = cache
    return cache


def _run(fn, *args, **kwargs):
    conn = connect()
    try:
        svc = SearchService(conn, actor="api/search")
        return fn(svc, *args, **kwargs)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    finally:
        conn.close()


def _run_cached(kind: str, key_parts: dict, fn, *args, **kwargs):
    """Like ``_run`` but honour opt-in QueryCache for identical params."""
    cache = _query_cache()
    if cache is None:
        return _run(fn, *args, **kwargs)
    from .query_cache import normalize_cache_key
    key = normalize_cache_key(kind=kind, query=str(key_parts.get("q") or ""),
                              generation_id=key_parts.get("generation_id"),
                              lang=key_parts.get("lang"),
                              country=key_parts.get("country"),
                              extra={k: v for k, v in key_parts.items()
                                     if k not in ("q", "lang", "country",
                                                  "generation_id")})
    hit = cache.get(key)
    if hit is not None:
        return hit
    out = _run(fn, *args, **kwargs)
    cache.put(key, out)
    return out


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/v1/indexes/active")
def index_active(region: str | None = None):
    if region:
        return _run(lambda s: s.active_generation(scope=region) or
                    {"generation_id": None})
    return _run(lambda s: (s.active_generation() or
                           {"generation_id": None}) | {
        "regions": s.active_generations()})


@app.get("/v1/indexes")
def index_list(limit: int = Query(50, ge=1, le=200)):
    return _run(lambda s: {"generations": s.list_generations(limit)})


@app.get("/v1/search")
def search(q: str = Query(..., max_length=MAX_Q),
           lang: str | None = None,
           country: str | None = None,
           type: str | None = Query(None, description="comma-separated feature types"),
           category: str | None = None,
           limit: int = Query(10, ge=1, le=MAX_LIMIT),
           bbox: str | None = Query(
               None,
               description="min_lon,min_lat,max_lon,max_lat; "
                           "min_lon>max_lon wraps the antimeridian"),
           proximity: str | None = None,
           viewbox: str | None = Query(
               None, description="alias of bbox"),
           region: str | None = Query(None, max_length=64)):
    qq = _q(q)
    return _run_cached(
        "search",
        {"q": qq, "lang": lang, "country": country, "region": region,
         "type": type, "category": category, "limit": _limit(limit),
         "bbox": bbox, "viewbox": viewbox, "proximity": proximity},
        lambda s: s.search(
            qq, lang=lang, country=country, region=region,
            feature_types=_feature_types(type), category=category,
            limit=_limit(limit),
            viewbox=_bbox(bbox) or _bbox(viewbox),
            proximity=_proximity(proximity)))


@app.get("/v1/geocode/forward")
def geocode_forward(q: str = Query(..., max_length=MAX_Q),
                    lang: str | None = None,
                    country: str | None = None,
                    type: str | None = None,
                    category: str | None = None,
                    limit: int = Query(10, ge=1, le=MAX_LIMIT),
                    bbox: str | None = Query(
                        None,
                        description="min_lon,min_lat,max_lon,max_lat; "
                                    "min_lon>max_lon wraps the antimeridian"),
                    proximity: str | None = None,
                    region: str | None = Query(None, max_length=64)):
    return _run(
        lambda s: s.geocode_forward(
            _q(q), lang=lang, country=country, region=region,
            feature_types=_feature_types(type), category=category,
            limit=_limit(limit), viewbox=_bbox(bbox),
            proximity=_proximity(proximity)))


@app.get("/v1/geocode/structured")
def geocode_structured(
        country: str | None = None, region: str | None = None,
        locality: str | None = None, neighbourhood: str | None = None,
        street: str | None = None, house_number: str | None = None,
        postal_code: str | None = None, q: str | None = None,
        category: str | None = None,
        limit: int = Query(10, ge=1, le=MAX_LIMIT)):
    fields = {k: v for k, v in {
        "country": country, "admin1": region, "admin2": None,
        "locality": locality, "neighbourhood": neighbourhood,
        "street": street, "house_number": house_number,
        "postal_code": postal_code, "q": q, "category": category,
    }.items() if v}
    if not fields:
        raise HTTPException(400, "at least one structured field required")
    return _run(lambda s: s.geocode_structured(fields,
                                               limit=_limit(limit)))


@app.get("/v1/geocode/reverse")
def geocode_reverse(lat: float = Query(..., ge=-90, le=90),
                    lon: float = Query(..., ge=-180, le=180),
                    limit: int = Query(5, ge=1, le=20),
                    region: str | None = Query(None, max_length=64)):
    return _run(lambda s: s.geocode_reverse(lat, lon, region=region,
                                            limit=_limit(limit)))


@app.get("/v1/autocomplete")
def autocomplete(q: str = Query(..., max_length=MAX_Q),
                 lang: str | None = None,
                 country: str | None = None,
                 limit: int = Query(8, ge=1, le=20),
                 proximity: str | None = None,
                 region: str | None = Query(None, max_length=64)):
    qq = _q(q)
    return _run_cached(
        "autocomplete",
        {"q": qq, "lang": lang, "country": country, "region": region,
         "limit": _limit(limit), "proximity": proximity},
        lambda s: s.autocomplete(qq, lang=lang, country=country,
                                 region=region,
                                 proximity=_proximity(proximity),
                                 limit=_limit(limit)))
