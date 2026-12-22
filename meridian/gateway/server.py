"""Meridian public API gateway (GEO-0010 / M8).

Run:  uvicorn meridian.gateway.server:app --port 8080

Public surface (all under /v1 unless noted):
  GET  /health                              liveness (unauthenticated)
  GET  /v1/system/health                    aggregated upstream health
  GET  /v1/system/capabilities              families, scopes, version
  GET  /v1/system/version
  ANY  /v1/{tiles,search,indexes,geocode,autocomplete,routing,raster}/*
                                             proxied to internal services
  GET  /v1/data/datasets|releases|releases/{key}|raster|coverage
  GET  /v1/data/artifacts/{id}              immutable download + sha256
  GET  /v1/styles[/{name}]                  basemap style documents
  GET  /v1/usage                            operator usage summary
                                             (admin token)
  Admin (X-Admin-Token == MERIDIAN_ADMIN_TOKEN):
  POST /v1/admin/keys                       issue API key
  POST /v1/admin/keys/{id}/revoke
  GET  /v1/admin/keys
  GET  /v1/admin/native                   cached Go worker probe (#67)

Auth: Bearer mrk_... API key (ADR-0015) on data-plane /v1 routes.
Admin/usage/raster-cache authenticate with X-Admin-Token alone
(MERIDIAN_ADMIN_TOKEN); they skip API-key verify, scopes, rate
limits, and usage metering. Rate limit + usage metering for API
keys are Postgres-backed and shared across workers.
"""
from __future__ import annotations

import logging
import os
import re
import secrets
import threading
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import (JSONResponse, Response,
                               StreamingResponse)
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from ..db import connect
from ..observability import incr, observe_timing, prometheus_text
from . import auth, catalogue, ratelimit
from .pgpool import GatewayPool, UsageBuffer, pool_size
from .proxy import (FAMILY_ROUTES, UPSTREAMS, UpstreamError,
                    aclose_client, get_client, open_request,
                    required_scope)

GATEWAY_VERSION = "0.1.0"


def _cors_origins() -> list[str]:
    raw = os.environ.get("MERIDIAN_CORS_ORIGINS")
    if raw:
        return [o.strip() for o in raw.split(",") if o.strip()]
    # dev default: local static hosts only — never implicit '*'
    return ["http://localhost:8080", "http://127.0.0.1:8080",
            "http://localhost:8000", "http://127.0.0.1:8000",
            "http://localhost:8090", "http://127.0.0.1:8090"]


log = logging.getLogger("meridian.gateway")

# Native acquire probe is off the public request path (#67): a daemon
# thread refreshes at least every 30s; /metrics and /v1/admin/native
# only read the snapshot.
_NATIVE_TTL_S = 30.0
_native_lock = threading.Lock()
_native_stop = threading.Event()
_native_cache: dict = {"at": 0.0, "value": None}


def _refresh_native_probe() -> None:
    try:
        from meridian.acquire import go_worker
        value = go_worker.probe_health()
    except Exception:
        value = None
    with _native_lock:
        _native_cache["at"] = time.monotonic()
        _native_cache["value"] = value


def native_probe_snapshot() -> dict | None:
    with _native_lock:
        return _native_cache["value"]


def _native_refresher() -> None:
    while not _native_stop.is_set():
        _refresh_native_probe()
        _native_stop.wait(_NATIVE_TTL_S)

_LOOPBACK_BINDS = frozenset({"127.0.0.1", "::1", "localhost"})


def _auth_disabled() -> bool:
    """Runtime read so tests can toggle MERIDIAN_GATEWAY_AUTH without reload."""
    return os.environ.get("MERIDIAN_GATEWAY_AUTH", "on") == "off"


def insecure_auth_bind_warning(bind: str | None = None) -> str | None:
    """Loud warning text when auth is off and the process is not loopback-bound.

    Bind comes from ``MERIDIAN_GATEWAY_BIND`` (default ``0.0.0.0``), matching
    how operators typically start uvicorn. Returning None means no warning.
    """
    if not _auth_disabled():
        return None
    host = (bind if bind is not None else os.environ.get(
        "MERIDIAN_GATEWAY_BIND", "0.0.0.0")).strip() or "0.0.0.0"  # nosec B104  # noqa: S104 — bind default string literal, not a socket bind
    if host in _LOOPBACK_BINDS:
        return None
    return (
        "MERIDIAN_GATEWAY_AUTH=off and bind "
        f"{host!r} is not loopback — data APIs are unauthenticated; "
        "admin/usage/raster-cache still require X-Admin-Token"
    )


def _require_strong_deploy_secrets() -> None:
    from ..ops.deploy_secrets import check_admin_token_for_startup
    err = check_admin_token_for_startup(
        os.environ.get("MERIDIAN_ADMIN_TOKEN"))
    if err:
        raise RuntimeError(err)


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    _require_strong_deploy_secrets()
    warn = insecure_auth_bind_warning()
    if warn:
        log.warning(warn)
    _native_stop.clear()
    threading.Thread(
        target=_native_refresher, name="native-probe", daemon=True,
    ).start()
    USAGE.record = ratelimit.record_usage
    USAGE.start()
    yield
    USAGE.stop()
    _native_stop.set()
    from . import drain as gateway_drain
    gateway_drain.begin_drain()
    await aclose_client()
    gateway_drain.clear_drain()



app = FastAPI(title="Meridian API", version=GATEWAY_VERSION,
              description="Unified public transport for Meridian "
                          "vector tiles, search, geocoding, routing "
                          "and raster services.",
              lifespan=_lifespan)
# Back-compat alias; prefer _auth_disabled() so env changes are visible.
AUTH_DISABLED = _auth_disabled()

# Process-local pool: factory looks up ``connect`` at checkout so tests
# that patch ``server.connect`` still intercept. Size: MERIDIAN_GATEWAY_POOL_SIZE.
POOL = GatewayPool(lambda: connect(), pool_size())
USAGE = UsageBuffer(POOL)


def _err(status: int, code: str, message: str, request_id: str,
         **extra) -> JSONResponse:
    headers = {"x-request-id": request_id}
    retry_after = extra.get("retry_after")
    if retry_after is not None:
        headers["Retry-After"] = str(int(retry_after))
    limit = extra.pop("rate_limit", None)
    remaining = extra.pop("rate_remaining", None)
    if limit is not None:
        headers["X-RateLimit-Limit"] = str(int(limit))
    if remaining is not None:
        headers["X-RateLimit-Remaining"] = str(max(0, int(remaining)))
    return JSONResponse(status_code=status, headers=headers, content={
        "error": {"code": code, "message": message,
                  "request_id": request_id, **extra}})


def _rid_from_request(request: Request) -> str:
    rid = getattr(request.state, "rid", None)
    if rid:
        return rid
    return _sanitize_request_id(request.headers.get("x-request-id"))


def _code_for_status(status: int) -> str:
    return {
        400: "bad_request",
        401: "unauthorized",
        403: "forbidden",
        404: "not_found",
        409: "conflict",
        413: "payload_too_large",
        422: "validation_error",
        429: "rate_limited",
        502: "bad_gateway",
        503: "upstream_unavailable",
    }.get(status, "http_error")


@app.exception_handler(HTTPException)
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Map FastAPI/Starlette HTTPException into the documented envelope (#9)."""
    rid = _rid_from_request(request)
    detail = exc.detail
    if isinstance(detail, dict) and isinstance(detail.get("error"), dict):
        err = detail["error"]
        code = str(err.get("code") or _code_for_status(exc.status_code))
        message = str(err.get("message") or "error")
        return _err(exc.status_code, code, message, rid)
    if isinstance(detail, str):
        return _err(exc.status_code, _code_for_status(exc.status_code),
                    detail, rid)
    return _err(exc.status_code, _code_for_status(exc.status_code),
                str(detail), rid)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request,
                                       exc: RequestValidationError):
    rid = _rid_from_request(request)
    return _err(422, "validation_error", "request validation failed", rid)


def _apply_rate_headers(resp, key: dict | None, used: int | None) -> None:
    if key is None:
        return
    limit = int(key["rate_limit_rpm"])
    resp.headers["X-RateLimit-Limit"] = str(limit)
    if used is not None:
        resp.headers["X-RateLimit-Remaining"] = str(max(0, limit - int(used)))


PROXY_FAMILIES = set(FAMILY_ROUTES)

# Paths that expose operator/internal detail even though they live
# under a public family — gated on X-Admin-Token like /v1/admin/*.
ADMIN_PATHS = {"/v1/raster/cache"}

MAX_BODY_BYTES = int(os.environ.get(
    "MERIDIAN_MAX_BODY_BYTES", str(4 * 1024 * 1024)))


class PayloadTooLarge(Exception):
    pass


async def _read_body_limited(request: Request) -> bytes:
    """Buffer a request body with a hard byte cap. Content-Length is
    only a fast-path hint — the stream is counted regardless, so a
    missing/lying header cannot bypass the limit."""
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_BODY_BYTES:
        raise PayloadTooLarge()
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_BODY_BYTES:
            raise PayloadTooLarge()
        chunks.append(chunk)
    return b"".join(chunks)


_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _sanitize_request_id(value: str | None) -> str:
    """Accept only [A-Za-z0-9._-]{1,64}; otherwise mint a fresh id (#13)."""
    raw = (value or "").strip()
    if _REQUEST_ID_RE.fullmatch(raw):
        return raw
    return uuid.uuid4().hex[:16]


def _utf8_capped(value: str | bytes | None, *, max_len: int = 4096) -> bytes:
    """Encode a header/env token for compare_digest without raising."""
    if value is None:
        return b""
    if isinstance(value, bytes):
        raw = value
    else:
        raw = str(value).encode("utf-8", errors="surrogateescape")
    if len(raw) > max_len:
        return b""
    return raw


def _admin_ok(request: Request) -> bool:
    """Constant-time admin token check. Hostile/non-ASCII headers are 403, not 500."""
    token = os.environ.get("MERIDIAN_ADMIN_TOKEN") or ""
    given = request.headers.get("x-admin-token") or ""
    if not token:
        return False
    expected = _utf8_capped(token)
    provided = _utf8_capped(given)
    if not expected or len(expected) != len(provided):
        return False
    try:
        return secrets.compare_digest(provided, expected)
    except (TypeError, ValueError):
        return False


def _sync_auth(raw: str | None, family: str, needs_admin: bool,
               headers: dict):
    """Blocking auth + rate-limit on a pooled connection (not the loop)."""
    conn = POOL.acquire()
    discard = False
    try:
        key = auth.verify_key(conn, raw)
        scope = required_scope(family)
        if (not needs_admin) and scope:
            auth.check_scope(key, family)
        auth.check_origin(key, headers)
        auth.check_daily_quota(conn, key)
        ok, rl_used, retry = ratelimit.check_and_increment(
            conn, key["key_id"], family, key["rate_limit_rpm"])
        if not ok:
            return ("limited", key, retry)
        if auth.should_touch(key["key_id"]):
            auth.touch_key(conn, key["key_id"])
        conn.commit()
        # Do not hold this connection while upstream work runs.
        return ("ok", key, rl_used)
    except auth.AuthError as exc:
        return ("auth", exc)
    except Exception:
        discard = True
        raise
    finally:
        POOL.release(conn, discard=discard)


@app.middleware("http")
async def access_control(request: Request, call_next):
    """Request-id, auth, scope, rate limit, usage metering.

    Proxy families stream upstream bytes through a generator whose
    finally-block performs usage metering and connection cleanup —
    metering therefore reflects the completed transfer, and client
    disconnects still finalize correctly. Owned routes fall through
    to normal FastAPI routing."""
    rid = _sanitize_request_id(request.headers.get("x-request-id"))
    request.state.rid = rid
    path = request.url.path
    t0 = time.time()
    key = None
    rl_used: int | None = None

    if request.method == "OPTIONS" or path == "/health" \
            or not path.startswith("/v1/"):
        resp = await call_next(request)
        resp.headers["x-request-id"] = rid
        return resp

    parts = path.strip("/").split("/")
    seg = parts[1] if len(parts) > 1 else "system"
    family = seg if seg in PROXY_FAMILIES or seg in (
        "data", "styles", "system", "usage", "admin") else "other"
    needs_admin = family in ("admin", "usage") \
        or path in ADMIN_PATHS

    # Admin surface is a distinct credential class (#5, #7): X-Admin-Token
    # alone is sufficient. API-key verify/scope/rate-limit/metering do not
    # apply, so the first key can be issued over HTTP without a bootstrap
    # key. MERIDIAN_GATEWAY_AUTH=off still cannot skip this gate.
    if needs_admin:
        given = request.headers.get("x-admin-token") or ""
        token = os.environ.get("MERIDIAN_ADMIN_TOKEN") or ""
        if not given:
            return _err(401, "unauthorized",
                        "admin endpoints require X-Admin-Token",
                        rid)
        if not token or not _admin_ok(request):
            return _err(403, "forbidden",
                        "admin endpoints require X-Admin-Token",
                        rid)
        # Fall through to owned/proxy handlers without API-key checks.
    elif not _auth_disabled():
        raw = auth.extract_key(request.headers)
        peer = request.client.host if request.client else None
        ip = auth.client_ip(request.headers, peer)
        if not auth.key_shape_ok(raw):
            if not auth.failed_auth_allow(ip):
                return _err(429, "rate_limited",
                            "too many failed authentication attempts",
                            rid, retry_after=60)
            return _err(401, "unauthorized",
                        "missing or malformed API key", rid)
        digest = auth.hash_key(raw)
        if auth.negative_cached(digest):
            if not auth.failed_auth_allow(ip):
                return _err(429, "rate_limited",
                            "too many failed authentication attempts",
                            rid, retry_after=60)
            return _err(401, "unauthorized", "invalid API key", rid)
        try:
            hdrs = {k.lower(): v for k, v in request.headers.items()}
            outcome = await run_in_threadpool(
                _sync_auth, raw, family, needs_admin, hdrs)
        except Exception:
            log.warning("gateway auth database error", exc_info=True)
            return _err(503, "upstream_unavailable",
                        "database unavailable", rid)
        kind = outcome[0]
        if kind == "auth":
            exc = outcome[1]
            if exc.status == 401:
                auth.negative_put(digest)
                if not auth.failed_auth_allow(ip):
                    return _err(429, "rate_limited",
                                "too many failed authentication attempts",
                                rid, retry_after=60)
            code = "unauthorized" if exc.status == 401 else "forbidden"
            return _err(exc.status, code, str(exc), rid)
        if kind == "limited":
            key, retry = outcome[1], outcome[2]
            return _err(429, "rate_limited",
                        f"rate limit exceeded for family '{family}'",
                        rid, retry_after=retry,
                        rate_limit=key["rate_limit_rpm"],
                        rate_remaining=0)
        key, rl_used = outcome[1], outcome[2]

    def _meter(status: int) -> None:
        if key is None:
            return
        ms = int((time.time() - t0) * 1000)
        USAGE.enqueue(
            key_id=key["key_id"],
            key_prefix=key["prefix"],
            family=family, method=request.method,
            path=path, status=status, duration_ms=ms)

    if family in PROXY_FAMILIES:
        try:
            body = await _read_body_limited(request) \
                if request.method not in ("GET", "HEAD") else b""
            stream = await open_request(
                request.method, path, request.url.query,
                {k.lower(): v for k, v in request.headers.items()},
                body, rid)
        except PayloadTooLarge:
            _meter(413)
            return _err(413, "payload_too_large",
                        f"request body exceeds {MAX_BODY_BYTES} bytes",
                        rid)
        except UpstreamError as exc:
            _meter(503)
            return _err(503, "upstream_unavailable", str(exc), rid)
        except ValueError as exc:
            _meter(404)
            return _err(404, "not_found", str(exc), rid)
        except Exception:  # noqa: BLE001
            _meter(500)
            return _err(500, "internal", "internal error", rid)

        if request.method == "HEAD" or stream.status in (204, 304):
            await stream.aclose()
            _meter(stream.status)
            resp = Response(status_code=stream.status,
                            headers=stream.headers)
        else:
            async def _gen():
                try:
                    async for chunk in stream.aiter():
                        yield chunk
                finally:
                    await stream.aclose()
                    _meter(stream.status)
            resp = StreamingResponse(
                _gen(), status_code=stream.status,
                headers=stream.headers)
        resp.headers["x-request-id"] = rid
        _apply_rate_headers(resp, key, rl_used)
        return resp

    try:
        resp = await call_next(request)
    except Exception:  # noqa: BLE001 — never leak internals
        resp = _err(500, "internal", "internal error", rid)

    _meter(resp.status_code)
    resp.headers["x-request-id"] = rid
    _apply_rate_headers(resp, key, rl_used)
    return resp


def _metric_family(path: str) -> str:
    """Bounded label set — never the raw path (unbounded cardinality)."""
    if path == "/metrics":
        return "metrics"
    if path == "/health" or not path.startswith("/v1/"):
        return "other"
    parts = path.strip("/").split("/")
    seg = parts[1] if len(parts) > 1 else "system"
    return seg if seg in PROXY_FAMILIES or seg in (
        "data", "styles", "system", "usage", "admin") else "other"


@app.middleware("http")
async def drain_gate(request: Request, call_next):
    """Reject new work with 503 while the process is draining.

    Health and metrics stay available for probes / operators.
    """
    from . import drain as gateway_drain
    path = request.url.path
    if gateway_drain.is_draining() and path not in ("/health", "/metrics"):
        return JSONResponse(
            status_code=503,
            content={"error": {"code": "draining",
                               "message": "gateway shutting down"}},
            headers={"Retry-After": "5"},
        )
    return await call_next(request)


@app.middleware("http")
async def request_metrics(request: Request, call_next):
    """OUTERMOST middleware: counts every response (incl. 401/403/429 that
    access_control returns early) and times time-to-response-headers."""
    t0 = time.perf_counter()
    status = 500
    try:
        resp = await call_next(request)
        status = resp.status_code
        return resp
    finally:
        fam = _metric_family(request.url.path)
        incr("gateway.requests", family=fam, status=str(status))
        observe_timing("gateway.request", time.perf_counter() - t0, family=fam)


@app.get("/metrics", include_in_schema=False)
def metrics(request: Request):
    """Prometheus exposition. Fail-closed: needs X-Admin-Token (and the token
    must be configured) — metrics reveal traffic shape and are not public."""
    if not _admin_ok(request):
        return Response(status_code=403, content="forbidden\n", media_type="text/plain")
    body = prometheus_text(
        {"service": "meridian-gateway", "version": GATEWAY_VERSION},
        extra_labels={"worker": str(os.getpid())},
    )
    # Process-local rate-limit reservation gauges (ADR-0015 reserve batches).
    from . import ratelimit
    purged = ratelimit.purge_stale_reservations()
    snap = ratelimit.reservation_snapshot()
    wlab = f'{{worker="{os.getpid()}"}}'
    body += (
        "# HELP meridian_ratelimit_reserve_size Configured claim size.\n"
        "# TYPE meridian_ratelimit_reserve_size gauge\n"
        f"meridian_ratelimit_reserve_size{wlab} {snap['reserve_size']}\n"
        "# HELP meridian_ratelimit_units_held Local reserved units held.\n"
        "# TYPE meridian_ratelimit_units_held gauge\n"
        f"meridian_ratelimit_units_held{wlab} {snap['units_held']}\n"
        "# HELP meridian_ratelimit_bucket_count Local reservation buckets.\n"
        "# TYPE meridian_ratelimit_bucket_count gauge\n"
        f"meridian_ratelimit_bucket_count{wlab} {snap['bucket_count']}\n"
        "# HELP meridian_ratelimit_stale_purged Buckets dropped this scrape.\n"
        "# TYPE meridian_ratelimit_stale_purged gauge\n"
        f"meridian_ratelimit_stale_purged{wlab} {purged.get('removed', 0)}\n"
    )
    from meridian import db_budget
    bud = db_budget.DEFAULT_BUDGET.snapshot()
    body += (
        "# HELP meridian_pg_budget_limit Process-local client connection budget.\n"
        "# TYPE meridian_pg_budget_limit gauge\n"
        f"meridian_pg_budget_limit{wlab} {bud['limit']}\n"
        "# HELP meridian_pg_budget_open Open client connections in budget.\n"
        "# TYPE meridian_pg_budget_open gauge\n"
        f"meridian_pg_budget_open{wlab} {bud['open']}\n"
        "# HELP meridian_pg_budget_rejected Refused connects under budget.\n"
        "# TYPE meridian_pg_budget_rejected counter\n"
        f"meridian_pg_budget_rejected{wlab} {bud['rejected']}\n"
    )
    snap_n = native_probe_snapshot()
    native_up = 1 if snap_n and snap_n.get("ok") else 0
    body += (
        "# HELP meridian_native_acquire_up Cached Go acquire worker probe "
        "(1=ok). Refreshed off the request path every 30s.\n"
        "# TYPE meridian_native_acquire_up gauge\n"
        f"meridian_native_acquire_up{wlab} {native_up}\n"
    )
    return Response(content=body,
                    media_type="text/plain; version=0.0.4; charset=utf-8")


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_methods=["GET", "POST", "HEAD", "OPTIONS"],
    allow_credentials=False,
    allow_headers=["Authorization", "X-Api-Key", "X-Admin-Token",
                   "Content-Type", "Range", "If-None-Match",
                   "If-Modified-Since"],
    expose_headers=["ETag", "Content-Length", "Cache-Control",
                    "X-Request-Id", "X-RateLimit-Limit",
                    "X-RateLimit-Remaining", "Retry-After",
                    "X-Checksum-Sha256", "X-Attribution",
                    "X-Raster-Asset"],
    max_age=600,
)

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
                                       "isochrone, map-match",
                        "quality": "exploratory"},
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
    """Public version: gateway + API only. Native probes are admin-gated."""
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


@app.get("/v1/data/coverage")
def data_coverage():
    conn = connect()
    try:
        return catalogue.coverage(conn)
    finally:
        conn.close()


@app.get("/v1/data/freshness")
def data_freshness():
    conn = connect()
    try:
        return catalogue.freshness_report(conn)
    finally:
        conn.close()


@app.get("/v1/data/coverage/grid")
def data_coverage_grid(zoom: int = 4):
    conn = connect()
    try:
        return catalogue.coverage_grid(conn, zoom=zoom)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        conn.close()


@app.get("/v1/data/coverage/gaps")
def data_coverage_gaps(bbox: str, zoom: int = 4,
                       family: str = "vector_tiles"):
    """bbox = west,south,east,north. family ∈ vector_tiles|raster_tiles|
    routing."""
    conn = connect()
    try:
        return catalogue.coverage_gaps(
            conn, [float(v) for v in bbox.split(",")],
            zoom=zoom, family=family)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        conn.close()


@app.get("/v1/data/regions")
def data_regions():
    conn = connect()
    try:
        return catalogue.regions(conn)
    finally:
        conn.close()


@app.get("/v1/data/regions/{region_id}")
def data_region(region_id: str):
    conn = connect()
    try:
        return catalogue.region_detail(conn, region_id)
    finally:
        conn.close()


@app.get("/v1/data/regions/{region_id}/package")
def data_region_package(region_id: str):
    conn = connect()
    try:
        return catalogue.region_package(conn, region_id)
    finally:
        conn.close()


@app.get("/v1/data/coverage/cells")
def data_coverage_cells(zoom: int = 4, bbox: str | None = None):
    """Measured coverage index: per-cell staged vs served feature counts
    (GEO-0011 M9-D). bbox = west,south,east,north (optional)."""
    from .. import coverage
    conn = connect()
    try:
        return coverage.cell_grid(
            conn, zoom=zoom,
            bbox=[float(v) for v in bbox.split(",")] if bbox else None)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        conn.close()


@app.get("/v1/data/coverage/attribution")
def data_coverage_attribution(zoom: int = 6, limit: int = 50):
    """Per-country gap attribution and ranked 'promote next' list."""
    from .. import coverage
    conn = connect()
    try:
        return coverage.attribution(conn, zoom=zoom,
                                    limit=max(1, min(limit, 250)))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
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
def style_doc(name: str, request: Request):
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
        return _err(404, "not_found", "unknown style",
                    getattr(request.state, "rid", "-"))
    return doc


# ---------------- admin (operator token) ----------------

@app.post("/v1/admin/keys")
async def admin_create_key(request: Request):
    try:
        body = await request.json()
    except Exception:
        return _err(400, "bad_request", "invalid JSON body",
                    getattr(request.state, "rid", "-"))
    if not isinstance(body, dict):
        return _err(400, "bad_request", "JSON object body required",
                    getattr(request.state, "rid", "-"))
    conn = connect()
    try:
        from datetime import datetime
        exp = body.get("expires_at")
        try:
            exp_dt = datetime.fromisoformat(exp) if exp else None
        except (TypeError, ValueError):
            return _err(400, "bad_request",
                        "expires_at must be ISO-8601", "-")
        rpm = body.get("rate_limit_rpm", 600)
        res = auth.create_key(
            conn, actor=str(body.get("created_by", "operator"))[:200],
            label=(str(body["label"])[:200]
                   if body.get("label") is not None else None),
            scopes=body.get("scopes"),
            environment=body.get("environment", "dev"),
            rate_limit_rpm=int(rpm) if isinstance(rpm, int)
            or (isinstance(rpm, str) and rpm.isdigit()) else rpm,
            expires_at=exp_dt,
            allowed_origins=body.get("allowed_origins"),
            daily_quota=body.get("daily_quota"))
        return res
    except (ValueError, TypeError) as exc:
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


@app.get("/v1/admin/native")
def admin_native():
    """Cached Go acquire worker probe. Never execs on this request."""
    h = native_probe_snapshot()
    if h and h.get("ok"):
        return {
            "acquire": {
                "ok": True,
                "version": h.get("version"),
                "ops": h.get("ops") or [],
            }
        }
    return {"acquire": None}


@app.get("/v1/usage")
def usage(since_hours: int = 24):
    conn = connect()
    try:
        return ratelimit.usage_summary(conn, since_hours=since_hours)
    finally:
        conn.close()


# ---------------- proxied families (explicit routes for OpenAPI) ----

# Proxied families are declared per-method so the generated OpenAPI
# gets unique operationIds (a single api_route with GET+HEAD produced
# duplicate-operation warnings and ambiguous spec entries).
@app.api_route("/v1/tiles/{rest:path}", methods=["GET"],
               include_in_schema=True)
async def tiles_proxy_get(rest: str, request: Request):
    return await _proxy_only(request)


@app.api_route("/v1/tiles/{rest:path}", methods=["HEAD"],
               include_in_schema=True)
async def tiles_proxy_head(rest: str, request: Request):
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


@app.api_route("/v1/routing/{rest:path}", methods=["GET"],
               include_in_schema=True)
async def routing_proxy_get(rest: str, request: Request):
    return await _proxy_only(request)


@app.api_route("/v1/routing/{rest:path}", methods=["POST"],
               include_in_schema=True)
async def routing_proxy_post(rest: str, request: Request):
    return await _proxy_only(request)


@app.api_route("/v1/raster/{rest:path}", methods=["GET"],
               include_in_schema=True)
async def raster_proxy_get(rest: str, request: Request):
    return await _proxy_only(request)


@app.api_route("/v1/raster/{rest:path}", methods=["HEAD"],
               include_in_schema=True)
async def raster_proxy_head(rest: str, request: Request):
    return await _proxy_only(request)


async def _proxy_only(request: Request) -> Response:
    """OpenAPI-schema stand-ins for proxied families. Normally
    unreachable — the access-control middleware forwards these
    families inline — but kept functional if middleware ordering
    ever changes."""
    rid = getattr(request.state, "rid", uuid.uuid4().hex[:16])
    body = await _read_body_limited(request) \
        if request.method not in ("GET", "HEAD") else b""
    stream = await open_request(
        request.method, request.url.path, request.url.query,
        {k.lower(): v for k, v in request.headers.items()}, body, rid)
    if request.method == "HEAD" or stream.status in (204, 304):
        await stream.aclose()
        return Response(status_code=stream.status,
                        headers=stream.headers)

    async def _gen():
        async for chunk in stream.aiter():
            yield chunk
    return StreamingResponse(_gen(), status_code=stream.status,
                             headers=stream.headers)

