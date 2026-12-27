"""Reusable streaming OGC API Features acquisition adapter (GEO-0015 / Workstream B).

Acquires paginated GeoJSON FeatureCollections from any standards-compliant
OGC API Features endpoint (e.g. Kadaster PDOK, BKG, IGN, USGS, OGC portals):

- Runs the fail-closed rights/policy gate (`require_eligible`) before any network call.
- Every page and `rel="next"` pagination link is fetched via `downloader.fetch_bytes`
  (pinned-IP SSRF protection, redirect revalidation, per-page byte cap).
- Enforces explicit total byte cap, page cap, and feature cap.
- Streams features directly to a temp file (bounded memory — never holds all pages
  in RAM) and commits an immutable, SHA-256 content-addressed snapshot + manifest
  into `ArchiveStore`.
- Supports bounded retries on transient errors and cursor/checkpoint resume.
- Requests canonical OGC:CRS84 unless the caller overrides `crs`, and fails
  closed if returned coordinates look projected rather than lon/lat.
"""
from __future__ import annotations

import hashlib
import json
import os
import posixpath
import tempfile
import time
import urllib.parse
import uuid
from datetime import datetime, UTC
from pathlib import Path
from collections.abc import Callable

from ..archive.store import ArchiveStore
from ..profiler.profiler import profile_file
from . import downloader
from .engine import AcquisitionError, DATASETS_DIR, load_card
from .policy import require_eligible

DEFAULT_MAX_PAGE_BYTES = 16 * 1024 * 1024     # 16 MiB per page
DEFAULT_MAX_TOTAL_BYTES = 128 * 1024 * 1024   # 128 MiB per collection snapshot
DEFAULT_MAX_PAGES = 200
DEFAULT_MAX_FEATURES = 100_000
DEFAULT_PAGE_LIMIT = 100
DEFAULT_RETRIES = 2
# OGC API Features Part 2 / PDOK advertise this URI; the short token "CRS84"
# is rejected by PDOK BGT with HTTP 400.
CANONICAL_OGC_CRS_URI = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
_LONLAT_ABS_LIMITS = (180.0, 90.0)


class OgcAcquisitionError(AcquisitionError):
    pass


def _url_key(url: str) -> tuple[str, str, str]:
    """Normalised (scheme, netloc, path) for provenance comparison.

    Query strings are ignored: pagination parameters (limit, cursor) are
    request details, not identity. Mirrors the normalisation discipline of
    ``admission.units.normalize_admission_url``.
    """
    parts = urllib.parse.urlsplit((url or "").strip())
    if not parts.scheme or not parts.hostname:
        raise ValueError(f"bad url: {url!r}")
    scheme = parts.scheme.lower()
    host = parts.hostname.lower()
    port = parts.port
    if port and not ((scheme == "https" and port == 443)
                     or (scheme == "http" and port == 80)):
        netloc = f"{host}:{port}"
    else:
        netloc = host
    path = posixpath.normpath(urllib.parse.unquote(parts.path or "/"))
    if not path.startswith("/"):
        path = "/" + path
    return scheme, netloc, path


def _declared_access_urls(card: dict) -> list[str]:
    access = card.get("access") or {}
    urls = [u.get("url") for u in access.get("download_urls") or []
            if isinstance(u, dict) and u.get("url")]
    if access.get("api_endpoint"):
        urls.append(access["api_endpoint"])
    return [u for u in urls if isinstance(u, str)]


def endpoint_binding_status(card: dict, first_url: str) -> str | None:
    """Return a binding description if `first_url` is declared by the card.

    The fetched bytes inherit the card's licence identity, so the first page
    URL must be bound to the card's ``access`` block (review #195 / I4-1):

    - If the card declares ``download_urls`` under ``api_endpoint``, the
      URL's normalised scheme/host/path must equal one of them (query
      ignored) — this binds both endpoint and collection.
    - If ``download_urls`` are bulk files outside ``api_endpoint``, OGC
      item URLs may still bind to the declared ``api_endpoint`` path
      prefix. A bulk zip must not hide the OGC endpoint.
    - If the card declares only ``access.api_endpoint``, the URL must
      live under that endpoint (path-prefix on a boundary).

    Returns None when the URL is not bound to the card.
    """
    access = card.get("access") or {}
    declared_downloads = [u.get("url") for u in access.get("download_urls") or []
                          if isinstance(u, dict) and u.get("url")]
    try:
        ckey = _url_key(first_url)
    except ValueError:
        return None
    endpoint = access.get("api_endpoint")
    ekey = None
    if isinstance(endpoint, str) and endpoint:
        try:
            ekey = _url_key(endpoint)
        except ValueError:
            ekey = None

    def _under_endpoint(key) -> bool:
        if ekey is None:
            return False
        return key[:2] == ekey[:2] and (
            key[2] == ekey[2]
            or key[2].startswith(ekey[2].rstrip("/") + "/"))

    download_under_endpoint = False
    if declared_downloads:
        for d in declared_downloads:
            if not isinstance(d, str):
                continue
            try:
                dkey = _url_key(d)
            except ValueError:
                continue
            if dkey == ckey:
                return "card_declared_download_url"
            if _under_endpoint(dkey):
                download_under_endpoint = True
        # Enumerated OGC collection URLs stay fail-closed. A bulk file
        # URL on another path does not enumerate collections.
        if download_under_endpoint:
            return None
    if _under_endpoint(ckey):
        return "card_declared_api_endpoint"
    return None


def _find_next_link(payload: dict) -> str | None:
    """Return the `rel='next'` href from an OGC API Features page, if any."""
    links = payload.get("links")
    if not isinstance(links, list):
        return None
    for link in links:
        if not isinstance(link, dict):
            continue
        if str(link.get("rel") or "").lower() == "next":
            href = (link.get("href") or "").strip()
            if href:
                return href
    return None


def _build_collection_items_url(
    api_endpoint: str,
    collection_id: str,
    *,
    limit: int = DEFAULT_PAGE_LIMIT,
    bbox: tuple[float, float, float, float] | None = None,
    extra_params: dict[str, str] | None = None,
    crs: str | None = CANONICAL_OGC_CRS_URI,
) -> str:
    base = api_endpoint.rstrip("/")
    col = urllib.parse.quote(collection_id.strip(), safe="")
    if not col:
        raise ValueError("collection_id must be non-empty")
    params: dict[str, str] = {"f": "json", "limit": str(max(1, int(limit)))}
    if bbox is not None:
        w, s, e, n = bbox
        params["bbox"] = f"{w},{s},{e},{n}"
    if crs:
        params["crs"] = str(crs)
    if extra_params:
        for k, v in extra_params.items():
            params[str(k)] = str(v)
    return f"{base}/collections/{col}/items?{urllib.parse.urlencode(params)}"


def _ensure_query_param(url: str, key: str, value: str) -> str:
    """Return `url` with `key=value` set when the query does not already have `key`."""
    parts = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    if any(k == key for k, _ in query):
        return url
    query.append((key, value))
    return urllib.parse.urlunsplit((
        parts.scheme, parts.netloc, parts.path,
        urllib.parse.urlencode(query), parts.fragment,
    ))


def _iter_xy_positions(coords):
    """Yield (x, y) pairs from a GeoJSON coordinates value."""
    if not isinstance(coords, (list, tuple)) or not coords:
        return
    first = coords[0]
    if isinstance(first, (int, float)) and not isinstance(first, bool):
        if len(coords) >= 2 and isinstance(coords[1], (int, float)) and not isinstance(coords[1], bool):
            yield float(coords[0]), float(coords[1])
        return
    for child in coords:
        yield from _iter_xy_positions(child)


def _projected_coordinate_reason(features: list) -> str | None:
    """Return a reason if any coordinate is outside geographic lon/lat ranges.

    GeoJSON extractors default missing CRS to OGC:CRS84. PDOK BGT/BAG/BRK can
    emit EPSG:28992 metre coordinates when `crs` is set to the storage CRS, and
    those payloads omit a GeoJSON `crs` member. Silently labelling RD metres as
    lon/lat would corrupt canonical geometry, so acquisition fails closed.
    """
    lon_lim, lat_lim = _LONLAT_ABS_LIMITS
    for feat in features:
        if not isinstance(feat, dict):
            continue
        geom = feat.get("geometry")
        if not isinstance(geom, dict):
            continue
        geoms = [geom]
        if geom.get("type") == "GeometryCollection":
            geoms = [g for g in (geom.get("geometries") or []) if isinstance(g, dict)]
        for part in geoms:
            for x, y in _iter_xy_positions(part.get("coordinates")):
                if not (x == x and y == y):  # NaN
                    return f"non-finite coordinate ({x}, {y})"
                if abs(x) > lon_lim or abs(y) > lat_lim:
                    hint = ""
                    if 0.0 <= x <= 300_000.0 and 280_000.0 <= y <= 650_000.0:
                        hint = "; values are in Dutch RD (EPSG:28992) metre ranges"
                    return (
                        f"coordinate ({x}, {y}) is outside lon/lat bounds"
                        f"{hint}"
                    )
    return None


def acquire_ogc_collection(
    dataset_id: str,
    collection_id: str,
    archive: ArchiveStore,
    *,
    datasets_dir: str | Path = DATASETS_DIR,
    card: dict | None = None,
    api_endpoint: str | None = None,
    bbox: tuple[float, float, float, float] | None = None,
    limit: int = DEFAULT_PAGE_LIMIT,
    max_pages: int = DEFAULT_MAX_PAGES,
    max_features: int = DEFAULT_MAX_FEATURES,
    max_page_bytes: int = DEFAULT_MAX_PAGE_BYTES,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    timeout: float = downloader.DEFAULT_TIMEOUT,
    retries: int = DEFAULT_RETRIES,
    retry_backoff_s: float = 0.5,
    opener=None,
    resolver=None,
    allow_http: bool = False,
    start_url: str | None = None,
    allow_unbound_endpoint: bool = False,
    checkpoint_path: str | Path | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    crs: str | None = None,
) -> dict:
    """Acquire an OGC API Features collection into `archive` as a GeoJSON snapshot.

    Returns the archived acquisition manifest dictionary.
    """
    if card is None:
        card = load_card(datasets_dir, dataset_id)
    require_eligible(card)  # fail closed before any network I/O

    endpoint = api_endpoint or (card.get("access") or {}).get("api_endpoint")
    if not endpoint and not start_url:
        raise OgcAcquisitionError(
            f"{dataset_id}: no access.api_endpoint or start_url provided"
        )

    requested_crs = CANONICAL_OGC_CRS_URI if crs is None else str(crs).strip()
    if start_url:
        first_url = str(start_url)
        if requested_crs:
            first_url = _ensure_query_param(first_url, "crs", requested_crs)
    else:
        first_url = _build_collection_items_url(
            str(endpoint), collection_id, limit=limit, bbox=bbox,
            crs=requested_crs or None,
        )
    # The snapshot inherits the card's licence identity, so the fetched URL
    # must be bound to the card's access block — same discipline as
    # admission_url_matches for unit downloads (review #195 / I4-1).
    binding = endpoint_binding_status(card, first_url)
    if binding is None:
        if not allow_unbound_endpoint:
            raise OgcAcquisitionError(
                f"{dataset_id}: start/collection URL {first_url!r} is not "
                "declared in the dataset card's access block; refusing to "
                "stamp card licence identity on an unbound endpoint "
                "(pass allow_unbound_endpoint=True to override explicitly)"
            )
        binding = "unbound_operator_override"

    next_url: str | None = first_url
    started_dt = datetime.now(UTC)
    started_ts = time.time()
    seen_urls: set[str] = set()
    page_hashes: list[dict] = []
    total_raw_bytes = 0
    feature_count = 0
    pages_fetched = 0

    tmp_fd, tmp_name = tempfile.mkstemp(prefix=f"meridian-ogc-{dataset_id}-", suffix=".geojson")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(tmp_fd, "wb") as out:
            out.write(b'{"type":"FeatureCollection","features":[')
            first_feature = True

            while next_url is not None:
                if pages_fetched >= max_pages:
                    raise OgcAcquisitionError(
                        f"{dataset_id}/{collection_id}: exceeded max_pages={max_pages}"
                    )
                if next_url in seen_urls:
                    raise OgcAcquisitionError(
                        f"{dataset_id}/{collection_id}: pagination loop detected at {next_url}"
                    )
                seen_urls.add(next_url)

                raw: bytes | None = None
                last_err: Exception | None = None
                for attempt in range(max(0, int(retries)) + 1):
                    try:
                        raw = downloader.fetch_bytes(
                            next_url,
                            max_bytes=max_page_bytes,
                            timeout=timeout,
                            opener=opener,
                            resolver=resolver,
                            allow_http=allow_http,
                        )
                        break
                    except downloader.DownloadTooLarge:
                        raise
                    except downloader.UrlSafetyError:
                        raise
                    except Exception as exc:
                        last_err = exc
                        if attempt < retries:
                            sleep_fn(retry_backoff_s * (2 ** attempt))
                        else:
                            raise OgcAcquisitionError(
                                f"{dataset_id}/{collection_id}: fetch failed after "
                                f"{attempt + 1} attempts: {last_err}"
                            ) from exc

                assert raw is not None
                total_raw_bytes += len(raw)
                if total_raw_bytes > max_total_bytes:
                    raise downloader.DownloadTooLarge(
                        f"{dataset_id}/{collection_id}: cumulative bytes "
                        f"{total_raw_bytes} exceeded max_total_bytes={max_total_bytes}"
                    )

                try:
                    payload = json.loads(raw.decode("utf-8"))
                except Exception as exc:
                    raise OgcAcquisitionError(
                        f"{dataset_id}/{collection_id}: invalid JSON on page {pages_fetched + 1}: {exc}"
                    ) from exc

                if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
                    raise OgcAcquisitionError(
                        f"{dataset_id}/{collection_id}: expected GeoJSON FeatureCollection on page {pages_fetched + 1}"
                    )

                features = payload.get("features")
                if not isinstance(features, list):
                    raise OgcAcquisitionError(
                        f"{dataset_id}/{collection_id}: missing features list on page {pages_fetched + 1}"
                    )

                projected_reason = _projected_coordinate_reason(features)
                if projected_reason:
                    raise OgcAcquisitionError(
                        f"{dataset_id}/{collection_id}: refusing to archive "
                        f"non-lon/lat coordinates on page {pages_fetched + 1}: "
                        f"{projected_reason}. Request crs="
                        f"{CANONICAL_OGC_CRS_URI} and re-acquire; do not ingest "
                        "projected GeoJSON as OGC:CRS84"
                    )

                for feat in features:
                    if feature_count >= max_features:
                        raise OgcAcquisitionError(
                            f"{dataset_id}/{collection_id}: exceeded max_features={max_features}"
                        )
                    if not first_feature:
                        out.write(b",")
                    out.write(json.dumps(feat, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
                    first_feature = False
                    feature_count += 1

                pages_fetched += 1
                page_hashes.append({
                    "page": pages_fetched,
                    "url": next_url,
                    "bytes": len(raw),
                    "features": len(features),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                })

                candidate_next = _find_next_link(payload)
                if candidate_next:
                    # Resolve relative next links against the current page URL
                    next_url = urllib.parse.urljoin(next_url, candidate_next)
                    if requested_crs:
                        next_url = _ensure_query_param(
                            next_url, "crs", requested_crs)
                else:
                    next_url = None

                if checkpoint_path is not None:
                    Path(checkpoint_path).write_text(
                        json.dumps({
                            "dataset_id": dataset_id,
                            "collection_id": collection_id,
                            "pages_fetched": pages_fetched,
                            "features_fetched": feature_count,
                            "next_url": next_url,
                            "updated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        }, indent=2),
                        encoding="utf-8",
                    )

            out.write(b"]}\n")

        blob = archive.put_file(tmp_path)
        profile = profile_file(archive.blob_path(blob["sha256"]))
        manifest_id = str(uuid.uuid4())
        manifest = {
            "manifest_id": manifest_id,
            "dataset_id": dataset_id,
            "provider_id": card.get("provider_id"),
            "collection_id": collection_id,
            "adapter": "ogc_api_features/1.0",
            "acquired_at": started_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "duration_s": round(time.time() - started_ts, 3),
            "source_url": first_url,
            "requested_crs": requested_crs or None,
            "bbox": list(bbox) if bbox is not None else None,
            "pages_fetched": pages_fetched,
            "feature_count": feature_count,
            "raw_response_bytes": total_raw_bytes,
            "page_hashes": page_hashes,
            "blob": blob,
            "profile": profile,
            "licence_domain": card.get("licence_domain"),
            "licence_spdx": (card.get("licence") or {}).get("spdx_id"),
            "attribution": (card.get("licence") or {}).get("attribution"),
            "endpoint_binding": binding,
            "declared_access_urls": _declared_access_urls(card),
        }
        archive.write_manifest(manifest_id, manifest)
        return manifest
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
