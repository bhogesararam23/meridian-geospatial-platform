"""MeridianClient — Python client for the Meridian API gateway (GEO-0011 M9-L).

Mirrors the TypeScript SDK's surface. Standard library only.

* The API key is sent as ``Authorization: Bearer mrk_...`` — never in a URL.
* Redirects are REFUSED: following one could send the key to another host.
* Only safe requests (GET/HEAD) are retried, on 429/503, with exponential
  backoff; a ``Retry-After`` header (seconds) is honoured, capped at 30 s.
* Downloads are verified against the published SHA-256 and the partial file
  is removed on mismatch.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Iterable, Optional

from .errors import MeridianChecksumError, MeridianError, MeridianTimeoutError
from .types import (
    AutocompleteResponse,
    CoverageReport,
    DatasetCatalogue,
    SearchResponse,
)

IDEMPOTENT = {"GET", "HEAD"}
RETRY_STATUS = {429, 503}
MAX_RETRY_AFTER_S = 30.0
CHUNK = 1 << 20


def _seg(value) -> str:
    """Encode one path segment so caller ids cannot rewrite the URL path."""
    return urllib.parse.quote(str(value), safe="")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirect refused",
                                     headers, fp)


def _urllib_transport(method: str, url: str, headers: dict, body: Optional[bytes],
                      timeout: float):
    """-> (status, headers(lower-case keys), file-like body)."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        resp = opener.open(req, timeout=timeout)
        return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, e
    except (TimeoutError, urllib.error.URLError) as e:
        reason = getattr(e, "reason", e)
        if isinstance(e, TimeoutError) or isinstance(reason, TimeoutError) \
                or "timed out" in str(reason):
            raise MeridianTimeoutError(timeout) from None
        raise


class MeridianClient:
    def __init__(self, base_url: str, api_key: str, *, timeout: float = 30.0,
                 retries: int = 2, retry_delay: float = 0.25,
                 headers: Optional[dict] = None,
                 transport: Optional[Callable] = None,
                 sleep: Callable[[float], None] = time.sleep):
        p = urllib.parse.urlparse(base_url)
        if p.scheme not in ("http", "https") or not p.netloc:
            raise ValueError(f"base_url must be an http(s) URL, got {base_url!r}")
        if not api_key:
            raise ValueError("api_key is required")
        self.base_url = base_url.rstrip("/")
        self._key = api_key
        self.timeout, self.retries, self.retry_delay = timeout, retries, retry_delay
        self._extra = dict(headers or {})
        self._transport = transport or _urllib_transport
        self._sleep = sleep

    def __repr__(self) -> str:            # never leak the key into logs
        return f"MeridianClient(base_url={self.base_url!r})"

    # ------------------------------------------------------------ plumbing

    def _url(self, path: str, params: Optional[dict] = None) -> str:
        url = self.base_url + path
        q = [(k, str(v).lower() if isinstance(v, bool) else str(v))
             for k, v in (params or {}).items() if v is not None]
        return url + ("?" + urllib.parse.urlencode(q) if q else "")

    def _headers(self, json_body: bool = False, extra: Optional[dict] = None) -> dict:
        h = {"Authorization": f"Bearer {self._key}", "Accept": "application/json"}
        h.update(self._extra)
        if json_body:
            h["Content-Type"] = "application/json"
        h.update(extra or {})
        return h

    @staticmethod
    def _error(status: int, headers: dict, raw: bytes) -> MeridianError:
        code, msg, rid = "http_error", "", headers.get("x-request-id")
        try:
            e = json.loads(raw)["error"]
            code, msg = e.get("code", code), e.get("message", msg)
            rid = e.get("request_id") or rid
        except Exception:                      # noqa: BLE001 — non-JSON error body
            msg = raw[:200].decode("utf-8", "replace") if raw else ""
        if 300 <= status < 400:
            code, msg = "redirect_refused", "the server redirected; refusing to resend the API key"
        return MeridianError(status, code, msg, rid)

    def _send(self, method: str, url: str, headers: dict, body: Optional[bytes]):
        attempts = self.retries + 1 if method in IDEMPOTENT else 1
        for i in range(attempts):
            status, rh, fobj = self._transport(method, url, headers, body, self.timeout)
            if status in RETRY_STATUS and i < attempts - 1:
                try:
                    fobj.read()
                finally:
                    getattr(fobj, "close", lambda: None)()
                delay = self.retry_delay * (2 ** i)
                ra = rh.get("retry-after")
                if ra:
                    try:
                        delay = min(max(float(ra), 0.0), MAX_RETRY_AFTER_S)
                    except ValueError:
                        pass
                self._sleep(delay)
                continue
            return status, rh, fobj
        raise AssertionError("unreachable")

    def _read(self, fobj, n=None):
        try:
            return fobj.read() if n is None else fobj.read(n)
        except (TimeoutError, socket.timeout):     # distinct classes before Python 3.10
            raise MeridianTimeoutError(self.timeout) from None

    def _request(self, method: str, path: str, *, params: Optional[dict] = None,
                 body: Any = None) -> Any:
        data = None if body is None else json.dumps(body).encode("utf-8")
        status, rh, fobj = self._send(method, self._url(path, params),
                                      self._headers(json_body=data is not None), data)
        try:
            raw = self._read(fobj)
        finally:
            getattr(fobj, "close", lambda: None)()
        if not 200 <= status < 300:
            raise self._error(status, rh, raw)
        if not raw:
            return None
        try:
            return json.loads(raw)
        except ValueError:
            return raw.decode("utf-8", "replace")

    def _get(self, path: str, params: Optional[dict] = None) -> Any:
        return self._request("GET", path, params=params)

    def _post(self, path: str, body: Any) -> Any:
        return self._request("POST", path, body=body)

    def _download(self, path: str, dest: str, expected_sha256: Optional[str]) -> dict:
        status, rh, fobj = self._send("GET", self._url(path),
                                      self._headers(extra={"Accept": "*/*"}), None)
        try:
            if not 200 <= status < 300:
                raise self._error(status, rh, self._read(fobj))
            published = (rh.get("x-checksum-sha256") or "").lower() or None
            want = (expected_sha256 or published or "").lower() or None
            if expected_sha256 and published and expected_sha256.lower() != published:
                raise MeridianChecksumError(expected_sha256.lower(), published)
            h, n = hashlib.sha256(), 0
            tmp = dest + ".part"
            try:
                with open(tmp, "wb") as out:
                    while True:
                        chunk = self._read(fobj, CHUNK)
                        if not chunk:
                            break
                        h.update(chunk)
                        n += len(chunk)
                        out.write(chunk)
                got = h.hexdigest()
                if want and got != want:
                    raise MeridianChecksumError(want, got)
                os.replace(tmp, dest)
            except BaseException:
                if os.path.exists(tmp):
                    os.unlink(tmp)
                raise
        finally:
            getattr(fobj, "close", lambda: None)()
        return {"path": dest, "sha256": got, "size_bytes": n,
                "verified": want is not None}

    # --------------------------------------------------------------- system

    def system_health(self) -> dict:
        return self._get("/health")

    def system_capabilities(self) -> dict:
        return self._get("/v1/system/capabilities")

    def usage(self) -> dict:
        return self._get("/v1/usage")

    def health(self) -> dict:
        """Unauthenticated liveness probe (``GET /health``)."""
        status, headers, body = self._transport(
            "GET", self.base_url + "/health",
            {"Accept": "application/json"}, None, self.timeout)
        raw = body.read() if hasattr(body, "read") else b""
        if status >= 400:
            raise self._error(status, headers, raw)
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            return {"ok": status == 200, "raw": raw.decode("utf-8", "replace")}

    @staticmethod
    def is_gateway_draining(exc: BaseException) -> bool:
        """True when a request failed because the gateway is draining (503)."""
        if not isinstance(exc, MeridianError):
            return False
        if exc.status != 503:
            return False
        code = (exc.code or "").lower()
        msg = (str(exc) or "").lower()
        return "drain" in code or "drain" in msg or code in (
            "service_unavailable", "gateway_draining")

    @staticmethod
    def map_match_qc(result: dict) -> dict | None:
        """Return the ``qc`` block from a map-match response if present."""
        if not isinstance(result, dict):
            return None
        qc = result.get("qc")
        return qc if isinstance(qc, dict) else None

    @staticmethod
    def map_match_summary(result: dict) -> dict | None:
        """Compute map-match QC including edge-transition breaks when possible.

        Prefers an embedded ``qc`` block; otherwise runs
        ``meridian.routing.map_match_qc.summarize_map_match``.
        """
        if not isinstance(result, dict):
            return None
        embedded = MeridianClient.map_match_qc(result)
        if embedded is not None and (
                "edge_transition_break_count" in embedded
                or "match_fraction" in embedded):
            return embedded
        try:
            from meridian.routing.map_match_qc import summarize_map_match
        except ImportError:
            return embedded
        return summarize_map_match(result)

    @staticmethod
    def route_alternatives_summary(result: dict) -> dict | None:
        """Summarize penalty-method alternatives from a route response.

        Uses ``meridian.routing.alternatives_qc`` when available; returns
        None if the response has no alternatives payload.
        """
        if not isinstance(result, dict):
            return None
        alts = result.get("alternatives")
        if not isinstance(alts, list):
            return None
        try:
            from meridian.routing.alternatives_qc import summarize_alternatives
        except ImportError:
            return {
                "alternative_count": len(alts),
                "note": "alternatives_qc unavailable in this install",
            }
        # Build a find_alternatives-shaped dict from gateway response.
        return summarize_alternatives({
            "best": result.get("route") or result.get("best") or {},
            "best_cost": result.get("cost") or result.get("best_cost"),
            "alternatives": alts,
            "searches": result.get("searches"),
        })

    # ------------------------------------------------------ search / geocode

    def search(self, q: str, *, lang=None, country=None, type=None, category=None,
               limit=None, bbox=None, proximity=None, viewbox=None, region=None
               ) -> SearchResponse:
        """``GET /v1/search``. Hits include ``entity_class``, ``admin1``,
        and ``admin2`` when the search service supplies them. The client
        does not invent missing admin names."""
        return self._get("/v1/search", dict(q=q, lang=lang, country=country, type=type,
                         category=category, limit=limit, bbox=bbox, proximity=proximity,
                         viewbox=viewbox, region=region))

    def autocomplete(self, q: str, **params) -> AutocompleteResponse:
        """``GET /v1/autocomplete``. Suggestions currently include
        ``entity_class`` and ``admin1``; ``admin2`` is passed through
        only when present."""
        return self._get("/v1/autocomplete", dict(q=q, **params))

    def geocode_forward(self, q: str, **params) -> SearchResponse:
        return self._get("/v1/geocode/forward", dict(q=q, **params))

    def geocode_structured(self, **fields) -> SearchResponse:
        return self._get("/v1/geocode/structured", fields)

    def geocode_reverse(self, lat: float, lon: float, **params) -> SearchResponse:
        return self._get("/v1/geocode/reverse", dict(lat=lat, lon=lon, **params))

    # --------------------------------------------------------------- routing

    def route(self, coordinates: Iterable, *, profile=None, objective=None,
              alternatives=None, strict_direction=None) -> dict:
        body = {"coordinates": [list(c) for c in coordinates]}
        for k, v in (("profile", profile), ("objective", objective),
                     ("alternatives", alternatives),
                     ("strict_direction", strict_direction)):
            if v is not None:
                body[k] = v
        return self._post("/v1/routing/route", body)

    def matrix(self, sources: Iterable, targets: Iterable, *, profile=None,
               strict_direction=None) -> dict:
        body = {"sources": [list(c) for c in sources], "targets": [list(c) for c in targets]}
        if profile is not None:
            body["profile"] = profile
        if strict_direction is not None:
            body["strict_direction"] = strict_direction
        return self._post("/v1/routing/matrix", body)

    def nearest(self, lon: float, lat: float, **params) -> dict:
        return self._get("/v1/routing/nearest", dict(lon=lon, lat=lat, **params))

    def isochrone(self, coordinate, **opts) -> dict:
        return self._post("/v1/routing/isochrone", dict(coordinate=list(coordinate), **opts))

    def map_match(self, points: Iterable, **opts) -> dict:
        return self._post("/v1/routing/map-match", dict(points=[list(p) for p in points], **opts))

    # ----------------------------------------------------- tiles / raster / styles

    def tilesets(self) -> dict:
        return self._get("/v1/tiles")

    def raster_assets(self) -> dict:
        return self._get("/v1/raster/assets")

    def raster_tilesets(self) -> dict:
        return self._get("/v1/raster/tilesets", {"status": "active"})

    def raster_tile_url(self, tileset_key: str, z: int, x: int, y: int, fmt: str = "png") -> str:
        return (f"{self.base_url}/v1/raster/tilesets/"
                f"{_seg(tileset_key)}/{int(z)}/{int(x)}/{int(y)}.{fmt}")

    def styles(self) -> dict:
        return self._get("/v1/styles")

    def style(self, name: str) -> dict:
        return self._get(f"/v1/styles/{_seg(name)}")

    # ------------------------------------------------ regions / coverage / data

    def regions(self) -> dict:
        """Active regional search generations."""
        return self._get("/v1/indexes/active")

    def region_packages(self) -> dict:
        return self._get("/v1/data/regions")

    def region_package(self, region_id: str) -> dict:
        return self._get(f"/v1/data/regions/{_seg(region_id)}")

    def download_region_package(self, region_id: str, dest: str) -> dict:
        """Download the active ``.mrregion`` to ``dest``, verified against the
        published SHA-256 (response header AND the region record)."""
        info = self.region_package(region_id)
        return self._download(
            f"/v1/data/regions/{_seg(region_id)}/package",
            dest, info.get("package_sha256"))

    def coverage(self) -> CoverageReport:
        """``GET /v1/data/coverage``.

        Current gateways report search ``scope``/``scopes``, measured
        ``dimensions`` (administrative, streets/addresses, provenance),
        ``known_gaps``, and ``freshness`` cadence/snapshot summaries.
        ``dimensions.provenance.independently_verified_datasets`` is not
        implied by licence ``verified``. The client does not fill missing
        dimensions or freshness fields.
        """
        return self._get("/v1/data/coverage")

    def coverage_cells(self, zoom=None, bbox=None) -> dict:
        return self._get("/v1/data/coverage/cells", dict(zoom=zoom, bbox=bbox))

    def coverage_attribution(self, zoom=None, limit=None) -> dict:
        return self._get("/v1/data/coverage/attribution", dict(zoom=zoom, limit=limit))

    def coverage_grid(self, zoom=None) -> dict:
        return self._get("/v1/data/coverage/grid", dict(zoom=zoom))

    def coverage_gaps(self, bbox: str, zoom=None, family=None) -> dict:
        return self._get("/v1/data/coverage/gaps", dict(bbox=bbox, zoom=zoom, family=family))

    def raster_catalogue(self) -> dict:
        """Raster datasets/assets in the data catalogue."""
        return self._get("/v1/data/raster")

    def freshness(self) -> dict:
        return self._get("/v1/data/freshness")

    def datasets(self) -> DatasetCatalogue:
        """Public dataset catalogue (``GET /v1/data/datasets``).

        Returns ``{"datasets": [...]}``. Each item follows
        :class:`meridian_client.types.DatasetInfo` when the gateway
        supplies transparency fields (licence, SPDX, attribution,
        verification, known limitations, dates, staleness).
        ``independently_verified`` is false when the card is not
        independently reviewed, even if ``licence.verification.status``
        is ``verified``. The client does not invent missing fields.
        """
        return self._get("/v1/data/datasets")

    def releases(self, dataset_id: Optional[str] = None) -> dict:
        return self._get("/v1/data/releases", dict(dataset_id=dataset_id))

    def release(self, release_key: str) -> dict:
        return self._get(f"/v1/data/releases/{_seg(release_key)}")

    def download_artifact(self, artifact_id: str, dest: str,
                          expected_sha256: Optional[str] = None) -> dict:
        return self._download(f"/v1/data/artifacts/{_seg(artifact_id)}",
                              dest, expected_sha256)
