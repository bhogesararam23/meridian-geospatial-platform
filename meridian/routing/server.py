"""Meridian Routing API v1 (GEO-0008 / M6, Workstream H).

Self-hostable FastAPI service. Domain logic lives in meridian.routing —
this module is transport only: validation, parameter binding, response
shaping, error mapping.

Run:  uvicorn meridian.routing.server:app --port 8791
"""
from __future__ import annotations

import math
import os

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..db import connect
from . import costing
from .service import RoutingService, MAX_SNAP_M, MAX_MATRIX_CELLS

app = FastAPI(
    title="Meridian Routing API",
    version="1.0.0",
    description="Independent road-network routing, navigation "
                "instructions and reachability services over Meridian's "
                "versioned routing graph generations.",
)

_origins = os.environ.get("MERIDIAN_ROUTING_CORS_ORIGINS", "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _origins.split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    max_age=600)

_ERRORS = {
    "no_active_graph": 503,
    "unsupported_profile": 400,
    "unsupported_objective": 400,
    "waypoint_count": 400,
    "invalid_coordinate": 400,
    "no_nearby_network": 404,
    "edge_not_in_profile": 404,
    "no_route": 404,
    "search_limit_exceeded": 504,
    "matrix_too_large": 400,
    "cost_out_of_range": 400,
    "trace_size": 400,
}


def _svc():
    return RoutingService(connect())


def _out(result: dict):
    if "error" in result:
        raise HTTPException(_ERRORS.get(result["error"], 500),
                            result.get("message", result["error"]))
    return result


def _check_coord(c) -> list[float]:
    try:
        lon, lat = float(c[0]), float(c[1])
    except (TypeError, IndexError, ValueError):
        raise HTTPException(400, "coordinates must be [lon, lat]")
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise HTTPException(400, "coordinates must be finite")
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise HTTPException(400, "coordinate out of range")
    return [lon, lat]


class RouteRequest(BaseModel):
    coordinates: list = Field(..., min_length=2, max_length=25,
                              description="[[lon,lat],...] CRS84 order")
    profile: str = "car"
    objective: str = "fastest"          # fastest | shortest
    alternatives: int = Field(0, ge=0, le=3)
    strict_direction: bool = Field(
        False,
        description="When true, refuse unknown-direction edges instead "
                    "of routing them both ways under the exploratory "
                    "assumption (#46).")


class MatrixRequest(BaseModel):
    sources: list = Field(..., min_length=1, max_length=20)
    targets: list = Field(..., min_length=1, max_length=20)
    profile: str = "car"
    strict_direction: bool = False


class IsochroneRequest(BaseModel):
    coordinate: list
    profile: str = "car"
    cost_s: float = Field(900.0, gt=0, le=4 * 3600)
    strict_direction: bool = False


class MapMatchRequest(BaseModel):
    points: list = Field(..., min_length=2, max_length=200)
    profile: str = "car"
    radius_m: float = Field(60.0, gt=0, le=500.0)
    strict_direction: bool = False


@app.get("/health")
def health():
    return {"status": "ok", "service": "meridian-routing"}


@app.get("/v1/routing/profiles")
def profiles():
    return {"profiles": sorted(costing.PROFILES),
            "objectives": ["fastest", "shortest"],
            "costing_version": costing.COSTING_VERSION,
            "speed_source": "estimated road-class speeds "
                            "(sources carry no speed limits)",
            "notes": ["access attributes unavailable in TIGER/Line "
                      "pilot source — all profiles traverse the same "
                      "edges with different cost models"]}


@app.get("/v1/routing/graphs/active")
def graph_active():
    from . import serve
    conn = connect()
    row = conn.execute(
        "SELECT generation_id, source_dataset_id, node_count,"
        " edge_count, minx, miny, maxx, maxy, licence_domains,"
        " activated_at, stats->>'largest_component_pct' lcp,"
        " stats->'package'->>'key' pkg_key"
        " FROM routing_graph_generations WHERE status='active'"
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(404, "no active routing graph")
    return {"generation_id": str(row[0]), "source_dataset_id": row[1],
            "node_count": row[2], "edge_count": row[3],
            "bbox": {"minx": row[4], "miny": row[5],
                     "maxx": row[6], "maxy": row[7]},
            "licence_domains": row[8], "activated_at": str(row[9]),
            "largest_component_pct": row[10],
            "package_key": row[11],
            "serve_from_package_env": serve.from_package_enabled(),
            "rust_router_env": _rust_router_env()}


def _rust_router_env() -> dict:
    """Disclose opt-in Rust mrgbin search flags (never enables them)."""
    import os
    from . import rust_router
    mrg = os.environ.get("MERIDIAN_MRGBIN", "").strip()
    return {
        "MERIDIAN_RUST_ROUTER": rust_router.rust_router_enabled(),
        "MERIDIAN_MRGBIN_set": bool(mrg),
        "meridian_geo_bin_found": rust_router.geo_bin() is not None,
        "note": (
            "When package serve + rust flags are set, route responses may "
            "include router=rust_mrgbin; default remains python/postgis."
        ),
    }


@app.post("/v1/routing/route")
def route(req: RouteRequest):
    """Point-to-point route. Optional fields in the JSON body response:
    ``serve_path`` (postgis|package) and ``router`` (python|rust_mrgbin)
    when those opt-in paths are enabled via environment flags."""
    coords = [_check_coord(c) for c in req.coordinates]
    from . import serve
    conn = connect()
    try:
        return _out(serve.route(
            conn, coords, profile=req.profile,
            objective=req.objective,
            alternatives=req.alternatives,
            strict_direction=req.strict_direction))
    finally:
        conn.close()


@app.post("/v1/routing/matrix")
def matrix(req: MatrixRequest):
    src = [_check_coord(c) for c in req.sources]
    tgt = [_check_coord(c) for c in req.targets]
    return _out(_svc().matrix(src, tgt, profile=req.profile,
                              strict_direction=req.strict_direction))


@app.get("/v1/routing/nearest")
def nearest(lon: float = Query(..., ge=-180, le=180),
            lat: float = Query(..., ge=-90, le=90),
            max_m: float = Query(MAX_SNAP_M, gt=0, le=MAX_SNAP_M),
            limit: int = Query(5, ge=1, le=20)):
    return _out(_svc().nearest(lon, lat, max_m=max_m, limit=limit))


@app.post("/v1/routing/isochrone")
def isochrone(req: IsochroneRequest):
    c = _check_coord(req.coordinate)
    return _out(_svc().isochrone(c[0], c[1], profile=req.profile,
                                 cost_s=req.cost_s,
                                 strict_direction=req.strict_direction))


@app.post("/v1/routing/map-match")
def map_match(req: MapMatchRequest):
    pts = []
    for p in req.points:
        if isinstance(p, dict):
            pts.append({"lon": float(p["lon"]), "lat": float(p["lat"])})
        else:
            c = _check_coord(p)
            pts.append({"lon": c[0], "lat": c[1]})
    return _out(_svc().map_match(pts, profile=req.profile,
                                 radius_m=req.radius_m,
                                 strict_direction=req.strict_direction))
