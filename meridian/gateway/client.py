"""Thin synchronous Python client for the Meridian public API (M8).

Covers the gateway surface in ADR-0014/0015: system info, search,
geocoding, routing, vector/raster tiles, style + data catalogue.
Internal service URLs are never exposed — everything goes through the
gateway base URL with a ``mrk_...`` API key.

Example:
    from meridian.gateway.client import MeridianClient
    mc = MeridianClient("http://127.0.0.1:8800", api_key="mrk_d_...")
    print(mc.search("bern")["results"][:3])
"""
from __future__ import annotations

import httpx


class MeridianError(Exception):
    """Raised for non-2xx gateway responses; carries status + code."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message


class MeridianClient:
    def __init__(self, base_url: str, api_key: str, *,
                 timeout: float = 30.0):
        if not api_key.startswith("mrk_"):
            raise ValueError("api_key must be a mrk_... gateway key")
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "MeridianClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---------------- internals ----------------

    def _request(self, method: str, path: str, **kw):
        r = self._client.request(method, path, **kw)
        if r.status_code >= 400:
            code, msg = "error", r.reason_phrase
            try:
                err = r.json().get("error", {})
                code = err.get("code", code)
                msg = err.get("message", msg)
            except Exception:
                pass
            raise MeridianError(r.status_code, code, msg)
        return r

    def _get(self, path: str, **params):
        return self._request("GET", path, params=params).json()

    # ---------------- system ----------------

    def health(self) -> dict:
        return self._client.get("/health").json()

    def capabilities(self) -> dict:
        return self._get("/v1/system/capabilities")

    def version(self) -> dict:
        return self._get("/v1/system/version")

    # ---------------- search / geocode ----------------

    def search(self, q: str, **params) -> dict:
        return self._get("/v1/search", q=q, **params)

    def geocode_forward(self, query: str, **params) -> dict:
        return self._get("/v1/geocode/forward", q=query, **params)

    def geocode_reverse(self, lat: float, lon: float,
                        **params) -> dict:
        return self._get("/v1/geocode/reverse", lat=lat, lon=lon,
                         **params)

    def geocode_structured(self, **fields) -> dict:
        return self._get("/v1/geocode/structured", **fields)

    def autocomplete(self, q: str, **params) -> dict:
        return self._get("/v1/autocomplete", q=q, **params)

    # ---------------- routing ----------------

    def route(self, payload: dict) -> dict:
        return self._request("POST", "/v1/routing/route",
                             json=payload).json()

    # ---------------- tiles / styles ----------------

    def tilesets(self) -> dict:
        return self._get("/v1/tiles")

    def styles(self) -> dict:
        return self._get("/v1/styles")

    def style(self, name: str) -> dict:
        return self._get(f"/v1/styles/{name}")

    def tilejson(self, tileset_key: str, **params) -> dict:
        return self._get(f"/v1/tiles/{tileset_key}", **params)

    # ---------------- raster ----------------

    def raster_tilesets(self) -> dict:
        return self._get("/v1/raster/tilesets")

    def raster_assets(self) -> dict:
        return self._get("/v1/raster/assets")

    def raster_tile_url(self, tileset_key: str, z: int, x: int, y: int,
                        fmt: str = "png") -> str:
        """Public URL for a raster tile (caller fetches with auth or
        uses it in a style source)."""
        return (f"/v1/raster/tilesets/{tileset_key}/{z}/{x}/{y}.{fmt}")

    # ---------------- data catalogue ----------------

    def datasets(self) -> dict:
        return self._get("/v1/data/datasets")

    def releases(self, dataset_id: str | None = None) -> dict:
        params = {"dataset_id": dataset_id} if dataset_id else {}
        return self._get("/v1/data/releases", **params)

    def release(self, release_key: str) -> dict:
        return self._get(f"/v1/data/releases/{release_key}")

    def artifact_bytes(self, artifact_id: str) -> bytes:
        return self._request(
            "GET", f"/v1/data/artifacts/{artifact_id}").content
