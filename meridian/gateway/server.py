"""Meridian public API gateway (GEO-0010 / M8).

Run:  uvicorn meridian.gateway.server:app --port 8080

Public surface (all under /v1 unless noted):
  GET  /health                              liveness (unauthenticated)
  GET  /v1/system/health                    aggregated upstream health
  GET  /v1/system/capabilities              families, scopes, version
  GET  /v1/system/version
  ANY  /v1/{tiles,search,indexes,geocode,autocomplete,routing,raster}/*
                                             proxied to internal services
  GET  /v1/data/datasets|releases|releases/{key}|raster
  GET  /v1/data/artifacts/{id}              immutable download + sha256
  GET  /v1/styles[/{name}]                  basemap style documents
  GET  /v1/usage                            operator usage summary
                                             (admin token)
  Admin (X-Admin-Token == MERIDIAN_ADMIN_TOKEN):
  POST /v1/admin/keys                       issue API key
  POST /v1/admin/keys/{id}/revoke
  GET  /v1/admin/keys

Auth: Bearer mrk_... API key (ADR-0015). Rate limit + usage metering
are Postgres-backed and shared across workers.
"""
from __future__ import annotations

import os
import time
import uuid

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from ..db import connect
from . import auth, catalogue, ratelimit
from .proxy import (FAMILY_ROUTES, UPSTREAMS, UpstreamError,
                    aclose_client, family_for, get_client,
                    proxy_request, required_scope)

GATEWAY_VERSION = "0.1.0"


def _cors_origins() -> list[str]:
    raw = os.environ.get("MERIDIAN_CORS_ORIGINS")
    if raw:
        return [o.strip() for o in raw.split(",") if o.strip()]
    # dev default: local static hosts only — never implicit '*'
    return ["http://localhost:8080", "http://127.0.0.1:8080",
            "http://localhost:8000", "http://127.0.0.1:8000"]


app = FastAPI(title="Meridian API", version=GATEWAY_VERSION,
              description="Unified public transport for Meridian "
                          "vector tiles, search, geocoding, routing "
                          "and raster services.")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_methods=["GET", "POST", "HEAD", "OPTIONS"],
    allow_credentials=False,
    allow_headers=["Authorization", "X-Api-Key", "X-Admin-Token",
                   "Content-Type", "Range", "If-None-Match",
                   "If-Modified-Since"],
    expose_headers=["ETag", "Content-Length", "Cache-Control",
                    "X-Request-Id", "X-RateLimit-Remaining",
                    "Retry-After", "X-Checksum-Sha256",
                    "X-Attribution", "X-Raster-Asset"],
    max_age=600,
)

AUTH_DISABLED = os.environ.get("MERIDIAN_GATEWAY_AUTH", "on") == "off"


def _err(status: int, code: str, message: str, request_id: str,
         **extra) -> JSONResponse:
    return JSONResponse(status_code=status, headers={
        "x-request-id": request_id}, content={
        "error": {"code": code, "message": message,
                  "request_id": request_id, **extra}})


PROXY_FAMILIES = set(FAMILY_ROUTES)


@app.middleware("http")
async def access_control(request: Request, call_next):
    """Request-id, auth, scope, rate limit, usage metering.

    Proxy families are forwarded inline; owned routes (/v1/system,
    /v1/data, /v1/styles, /v1/admin, /v1/usage) fall through to
    normal FastAPI routing. /health and OPTIONS pass through."""
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
    path = request.url.path
    t0 = time.time()
    conn = None
    key = None
    resp = None

    if request.method == "OPTIONS" or path == "/health" \
            or not path.startswith("/v1/"):
        resp = await call_next(request)
        resp.headers["x-request-id"] = rid
        return resp

    parts = path.strip("/").split("/")
    seg = parts[1] if len(parts) > 1 else "system"
    family = seg if seg in PROXY_FAMILIES or seg in (
        "data", "styles", "system", "usage", "admin") else "other"

    if not AUTH_DISABLED:
        raw = auth.extract_key(request.headers)
        try:
            conn = connect()
            key = auth.verify_key(conn, raw)
        except auth.AuthError as exc:
            if conn:
                conn.close()
            return _err(exc.status, "unauthorized", str(exc), rid)
        scope = required_scope(family)
        if family in ("admin", "usage"):
            token = os.environ.get("MERIDIAN_ADMIN_TOKEN")
            given = request.headers.get("x-admin-token", "")
            if not token or given != token:
                conn.close()
                return _err(403, "forbidden",
                            f"{family} endpoints require X-Admin-Token",
                            rid)
        elif scope:
            try:
                auth.check_scope(key, family)
            except auth.AuthError as exc:
                conn.close()
                return _err(exc.status, "forbidden", str(exc), rid)
        ok, _used, retry = ratelimit.check_and_increment(
            conn, key["key_id"], family, key["rate_limit_rpm"])
        if not ok:
            conn.close()
            return _err(429, "rate_limited",
                        f"rate limit exceeded for family '{family}'",
                        rid, retry_after=retry)
        auth.touch_key(conn, key["key_id"])
        conn.commit()

    try:
        if family in PROXY_FAMILIES:
            body = await request.body()
            status, headers, data = await proxy_request(
                request.method, path, request.url.query,
                dict(request.headers), body, rid)
            media = headers.pop("content-type",
                                 "application/octet-stream")
            resp = Response(data, status_code=status, headers=headers,
                            media_type=media)
        else:
            resp = await call_next(request)
    except UpstreamError as exc:
        resp = _err(503, "upstream_unavailable", str(exc), rid)
    except Exception:  # noqa: BLE001 — never leak internals
        resp = _err(500, "internal", "internal error", rid)

    ms = int((time.time() - t0) * 1000)
    if conn is not None:
        ratelimit.record_usage(
            conn, key_id=key["key_id"] if key else None,
            key_prefix=key["prefix"] if key else None,
            family=family, method=request.method,
            path=path, status=resp.status_code, duration_ms=ms)
        conn.commit()
        conn.close()
    resp.headers["x-request-id"] = rid
    if key is not None:
        resp.headers["x-ratelimit-limit"] = str(key["rate_limit_rpm"])
    return resp


@app.get("/health")
def health():
    return {"ok": True, "service": "meridian-gateway",
            "version": GATEWAY_VERSION}


@app.get("/v1/system/health")
async def system_health():
    """Aggregate upstream health with short timeouts."""
    out = {}
    client = get_client()
    for name, base in UPSTREAMS.items():
        try:
            r = await client.get(base + "/health", timeout=3.0)
            out[name] = {"ok": r.status_code == 200,
                         "status": r.status_code}
        except Exception:
            out[name] = {"ok": False, "status": "unreachable"}
    return {"ok": all(v["ok"] for v in out.values()),
            "services": out, "version": GATEWAY_VERSION}


@app.get("/v1/system/capabilities")
def capabilities():
    return {
        "version": GATEWAY_VERSION,
        "families": {
            "tiles": {"scope": "map:read",
                      "description": "vector tile archives, TileJSON, "
                                     "dynamic MVT"},
            "search": {"scope": "search:read",
                       "description": "full-text place search"},
            "geocode": {"scope": "geocode:read",
                        "description": "forward/structured/reverse "
                                       "geocoding + autocomplete"},
            "routing": {"scope": "routing:read",
                        "description": "route, matrix, nearest, "
                                       "isochrone, map-match"},
            "raster": {"scope": "map:read",
                       "description": "COG assets, STAC items, raster "
                                      "tiles (PNG/WebP/Terrarium)"},
            "data": {"scope": "data:read",
                     "description": "dataset/release catalogue and "
                                    "artifact downloads"},
            "styles": {"scope": "map:read",
                       "description": "basemap style documents"},
        },
        "scopes": list(auth.SCOPES),
        "auth": "Bearer mrk_... API key",
    }


@app.get("/v1/system/version")
def version():
    return {"version": GATEWAY_VERSION, "api": "v1"}


# ---------------- data catalogue ----------------

@app.get("/v1/data/datasets")
def data_datasets():
    conn = connect()
    try:
        return {"datasets": catalogue.list_datasets(conn)}
    finally:
        conn.close()


@app.get("/v1/data/releases")
def data_releases(dataset_id: str | None = None):
    conn = connect()
    try:
        return {"releases": catalogue.list_releases(conn, dataset_id)}
    finally:
        conn.close()


@app.get("/v1/data/releases/{release_key}")
def data_release(release_key: str):
    conn = connect()
    try:
        return catalogue.get_release(conn, release_key)
    finally:
        conn.close()


@app.get("/v1/data/artifacts/{artifact_id}")
def data_artifact(artifact_id: str, request: Request):
    conn = connect()
    try:
        return catalogue.download_artifact(
            conn, artifact_id, dict(request.headers))
    finally:
        conn.close()


@app.get("/v1/data/raster")
def data_raster():
    conn = connect()
    try:
        return catalogue.raster_catalogue(conn)
    finally:
        conn.close()


# ---------------- styles ----------------

BASEMAP_STYLES = {
    "meridian-dark": {
        "name": "Meridian Dark",
        "description": "Dark basemap: land, water, boundaries, "
                       "places, road casing where data exists.",
        "vector_source": "tileset",
    },
    "meridian-light": {
        "name": "Meridian Light",
        "description": "Light basemap variant.",
        "vector_source": "tileset",
    },
}


def _style_doc(name: str, tileset_key: str | None) -> dict | None:
    spec = BASEMAP_STYLES.get(name)
    if spec is None:
        return None
    src = {}
    layers = []
    if tileset_key:
        src["meridian"] = {
            "type": "pmtiles",
            "url": f"/v1/tiles/{tileset_key}/archive.pmtiles"}
        layers = [
            {"id": "land", "type": "fill", "source": "meridian",
             "source-layer": "country",
             "paint": {"fill-color": "#1b263b", "fill-opacity": 0.9}},
            {"id": "places", "type": "circle", "source": "meridian",
             "source-layer": "place",
             "paint": {"circle-radius": 3, "circle-color": "#ee6c4d"}},
            {"id": "places-label", "type": "symbol",
             "source": "meridian", "source-layer": "place",
             "layout": {"text-field": ["get", "name"],
                        "text-size": 11},
             "paint": {"text-color": "#e0e6f0"}},
        ]
    return {"version": 1, "name": spec["name"],
            "description": spec["description"],
            "metadata": {"meridian:tileset": tileset_key},
            "sources": src, "layers": layers}


@app.get("/v1/styles")
def styles():
    conn = connect()
    try:
        row = conn.execute(
            "SELECT tileset_key FROM tile_tilesets"
            " WHERE status='active' ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    finally:
        conn.close()
    key = row[0] if row else None
    return {"styles": [
        {"id": k, "name": v["name"],
         "url": f"/v1/styles/{k}",
         "tileset": key}
        for k, v in BASEMAP_STYLES.items()]}


@app.get("/v1/styles/{name}")
def style_doc(name: str):
    conn = connect()
    try:
        row = conn.execute(
            "SELECT tileset_key FROM tile_tilesets"
            " WHERE status='active' ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    finally:
        conn.close()
    doc = _style_doc(name, row[0] if row else None)
    if doc is None:
        return _err(404, "not_found", "unknown style", "-")
    return doc


# ---------------- admin (operator token) ----------------

@app.post("/v1/admin/keys")
async def admin_create_key(request: Request):
    body = await request.json()
    conn = connect()
    try:
        from datetime import datetime
        exp = body.get("expires_at")
        res = auth.create_key(
            conn, actor=body.get("created_by", "operator"),
            label=body.get("label"),
            scopes=body.get("scopes"),
            environment=body.get("environment", "dev"),
            rate_limit_rpm=int(body.get("rate_limit_rpm", 600)),
            expires_at=datetime.fromisoformat(exp) if exp else None)
        return res
    except ValueError as exc:
        return _err(400, "bad_request", str(exc), "-")
    finally:
        conn.close()


@app.post("/v1/admin/keys/{key_id}/revoke")
def admin_revoke_key(key_id: str):
    conn = connect()
    try:
        return auth.revoke_key(conn, key_id, "operator")
    except auth.AuthError as exc:
        return _err(exc.status, "not_found", str(exc), "-")
    finally:
        conn.close()


@app.get("/v1/admin/keys")
def admin_list_keys():
    conn = connect()
    try:
        return {"keys": auth.list_keys(conn)}
    finally:
        conn.close()


@app.get("/v1/usage")
def usage(since_hours: int = 24):
    conn = connect()
    try:
        return ratelimit.usage_summary(conn, since_hours=since_hours)
    finally:
        conn.close()


# ---------------- proxied families (explicit routes for OpenAPI) ----

@app.api_route("/v1/tiles/{rest:path}",
               methods=["GET", "HEAD"], include_in_schema=True)
async def tiles_proxy(rest: str, request: Request):
    return await _proxy_only(request)


@app.api_route("/v1/search", methods=["GET"], include_in_schema=True)
async def search_proxy(request: Request):
    return await _proxy_only(request)


@app.api_route("/v1/search/{rest:path}", methods=["GET"],
               include_in_schema=True)
async def search_proxy2(rest: str, request: Request):
    return await _proxy_only(request)


@app.api_route("/v1/geocode/{rest:path}", methods=["GET"],
               include_in_schema=True)
async def geocode_proxy(rest: str, request: Request):
    return await _proxy_only(request)


@app.api_route("/v1/autocomplete", methods=["GET"], include_in_schema=True)
async def autocomplete_proxy(request: Request):
    return await _proxy_only(request)


@app.api_route("/v1/routing/{rest:path}",
               methods=["GET", "POST"], include_in_schema=True)
async def routing_proxy(rest: str, request: Request):
    return await _proxy_only(request)


@app.api_route("/v1/raster/{rest:path}", methods=["GET", "HEAD"],
               include_in_schema=True)
async def raster_proxy(rest: str, request: Request):
    return await _proxy_only(request)


async def _proxy_only(request: Request) -> Response:
    body = await request.body()
    status, headers, data = await proxy_request(
        request.method, request.url.path, request.url.query,
        dict(request.headers), body,
        request.headers.get("x-request-id", uuid.uuid4().hex[:16]))
    media = headers.pop("content-type", "application/octet-stream")
    return Response(data, status_code=status, headers=headers,
                    media_type=media)


@app.on_event("shutdown")
async def _shutdown():
    await aclose_client()
