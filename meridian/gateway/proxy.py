"""Upstream proxy for the public gateway (ADR-0014).

Path-prefix forwarding to internal services with timeouts, streaming
bodies, request-id propagation and sanitized error mapping. The
gateway never exposes internal locators or stack traces.
"""
from __future__ import annotations

import os
import time
import uuid

import httpx

UPSTREAMS = {
    "tiles": os.environ.get("MERIDIAN_TILE_URL",
                            "http://127.0.0.1:8787"),
    "search": os.environ.get("MERIDIAN_SEARCH_URL",
                             "http://127.0.0.1:8790"),
    "routing": os.environ.get("MERIDIAN_ROUTING_URL",
                              "http://127.0.0.1:8791"),
    "raster": os.environ.get("MERIDIAN_RASTER_URL",
                             "http://127.0.0.1:8792"),
}

# public prefix -> (upstream key, path rewrite)
# rewrite: callable(public_path_after_/v1/) -> upstream path
import re


def _tiles_rewrite(family: str, tail: str) -> str:
    """/v1/tiles/{key}/... -> /tiles/{key}/... ;
    /v1/tiles/dynamic/... -> /dynamic/..."""
    if tail.startswith("/dynamic"):
        return tail
    if tail in ("", "/"):
        return "/tiles"
    return "/tiles" + tail


def _passthrough(family: str, tail: str) -> str:
    """Search/routing/raster upstreams already use the /v1 namespace —
    forward the public path unchanged."""
    return f"/v1/{family}{tail}"


FAMILY_ROUTES = {
    "tiles": ("tiles", _tiles_rewrite),
    "search": ("search", _passthrough),
    "indexes": ("search", _passthrough),
    "geocode": ("search", _passthrough),
    "autocomplete": ("search", _passthrough),
    "routing": ("routing", _passthrough),
    "raster": ("raster", _passthrough),
}

TIMEOUT = httpx.Timeout(connect=5.0, read=30.0, write=30.0, pool=5.0)
# tile/archive payloads can be large — longer read budget
BIG_READ = httpx.Timeout(connect=5.0, read=120.0, write=30.0, pool=5.0)

_client: httpx.AsyncClient | None = None


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=TIMEOUT,
                                    follow_redirects=False)
    return _client


async def aclose_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def family_for(path: str) -> str | None:
    """Return the route family for a /v1 path, or None if gateway-owned."""
    parts = path.strip("/").split("/")
    if len(parts) < 2 or parts[0] != "v1":
        return None
    return parts[1] if parts[1] in FAMILY_ROUTES else None


def required_scope(family: str) -> str | None:
    from .auth import FAMILY_SCOPE
    return FAMILY_SCOPE.get(family)


async def proxy_request(method: str, path: str, query: str,
                        headers: dict, body: bytes,
                        request_id: str) -> tuple[int, dict, bytes]:
    """Forward to the owning upstream. Returns (status, headers, body).
    Raises UpstreamError on transport failure."""
    family = family_for(path)
    if family is None:
        raise ValueError(f"no upstream for {path}")
    ukey, rewrite = FAMILY_ROUTES[family]
    base = UPSTREAMS[ukey]
    rest = path.strip("/")          # v1/<family>/<tail...>
    parts = rest.split("/")
    fam = parts[1]
    tail = "/" + "/".join(parts[2:]) if len(parts) > 2 else ""
    upstream_path = rewrite(fam, tail)
    url = base + upstream_path + (("?" + query) if query else "")

    fwd = {"x-request-id": request_id,
           "accept-encoding": "identity"}
    for h in ("range", "if-none-match", "if-modified-since",
              "content-type", "accept"):
        v = headers.get(h)
        if v:
            fwd[h] = v
    is_big = family == "tiles" and ".pmtiles" in path
    client = get_client()
    try:
        if method in ("GET", "HEAD"):
            to = BIG_READ if is_big else TIMEOUT
            req = client.build_request(
                method, url, headers=fwd,
                extensions={"timeout": to.as_dict()})
            resp = await client.send(req, stream=True)
        else:
            resp = await client.request(method, url, headers=fwd,
                                        content=body or None,
                                        timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        raise UpstreamError(f"{ukey} service unavailable: "
                            f"{type(exc).__name__}") from exc

    out_headers = {}
    for h in ("content-type", "content-length", "etag",
              "cache-control", "accept-ranges", "content-range",
              "last-modified", "x-raster-asset", "x-attribution"):
        v = resp.headers.get(h)
        if v:
            out_headers[h] = v
    out_headers["x-meridian-family"] = family
    out_headers["x-request-id"] = request_id
    if method == "HEAD":
        await resp.aclose()
        return resp.status_code, out_headers, b""
    data = await resp.aread()
    await resp.aclose()
    return resp.status_code, out_headers, data


class UpstreamError(Exception):
    pass
