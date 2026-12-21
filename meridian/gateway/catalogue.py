"""Public dataset/release/artifact catalogue (GEO-0010 §25–26).

Reads ONLY published/activated state — never staging tables, never
quarantined/rejected datasets, never internal storage paths.
"""
from __future__ import annotations

import json
import mimetypes
import os
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse, Response, StreamingResponse

from ..storage import _local_path, open_store_from_locator

_STREAM_CHUNK = 1024 * 1024


def _artifact_content_type(kind: str, locator: str) -> str:
    ctype = {"geojson": "application/geo+json",
             "manifest": "application/json",
             "pmtiles": "application/vnd.pmtiles",
             "geopackage": "application/geopackage+sqlite3",
             "geoparquet": "application/vnd.apache.parquet",
             "cog": "image/tiff; application=geotiff; "
                    "profile=cloud-optimized"}.get(kind)
    if ctype is None:
        ctype = mimetypes.guess_type(locator)[0] or "application/octet-stream"
    return ctype


def _parse_bytes_range(header: str | None, size: int) -> tuple[int, int] | None:
    if not header or size <= 0:
        return None
    h = header.strip()
    if not h.lower().startswith("bytes="):
        return None
    spec = h.split("=", 1)[1].split(",")[0].strip()
    start_s, dash, end_s = spec.partition("-")
    if dash != "-":
        return None
    try:
        if start_s == "":
            suffix = int(end_s)
            start = max(0, size - suffix)
            end = size - 1
        else:
            start = int(start_s)
            end = int(end_s) if end_s else size - 1
    except ValueError:
        return None
    if start < 0 or start >= size or end < start:
        return None
    return start, min(end, size - 1)


def _iter_store_range(store, locator: str, start: int, end: int):
    pos = start
    while pos <= end:
        last = min(pos + _STREAM_CHUNK - 1, end)
        yield store.get_range(locator, pos, last)
        pos = last + 1


def list_datasets(conn) -> list[dict]:
    """Datasets eligible for distribution — admission_status accepted or
    accepted_with_restrictions only (quarantined/rejected/candidate
    never surface). Metadata comes from the registered dataset card
    (record JSONB); no staging internals are exposed."""
    rows = conn.execute(
        "SELECT d.dataset_id, d.provider_id, d.record"
        " FROM datasets d ORDER BY d.dataset_id").fetchall()
    out = []
    for r in rows:
        rec = r[2] if isinstance(r[2], dict) else json.loads(r[2] or "{}")
        status = rec.get("admission_status")
        if status not in ("accepted", "accepted_with_restrictions"):
            continue
        lic = rec.get("licence") or {}
        ver = lic.get("verification") or {}
        perms = lic.get("permissions") or {}
        qual = rec.get("quality") or {}
        cur_rel = rec.get("current_release") or {}
        dates = rec.get("dates") or {}
        # dataset_releases is the canonical per-dataset release
        # registry (text release_id); the M5 publication `releases`
        # table is a separate uuid-keyed unit surfaced via
        # /v1/data/releases.
        rel_count = conn.execute(
            "SELECT count(*) FROM dataset_releases"
            " WHERE dataset_id=%s", (r[0],)).fetchone()[0]
        out.append({
            "dataset_id": r[0], "provider_id": r[1],
            "title": rec.get("title"), "category": rec.get("category"),
            "version": cur_rel.get("version"),
            "admission_status": status,
            "licence_domain": rec.get("licence_domain"),
            "licence": {
                "name": lic.get("name"),
                "spdx_id": lic.get("spdx_id"),
                "licence_url": lic.get("licence_url"),
                "attribution": lic.get("attribution"),
                "restrictions": lic.get("restrictions") or [],
                "permissions": {
                    "redistribution": perms.get("redistribution", "unknown"),
                    "commercial_use": perms.get("commercial_use", "unknown"),
                    "share_alike": perms.get("share_alike", "unknown"),
                },
                "verification": {
                    "status": ver.get("status", "unknown"),
                    "evaluated_at": ver.get("evaluated_at"),
                    "observed_at": ver.get("observed_at"),
                    "rule_version": ver.get("rule_version"),
                },
            },
            "independently_verified": ver.get("status") == "verified",
            "redistributable": perms.get("redistribution") == "yes",
            "dates": {
                "published": dates.get("published"),
                "last_updated": dates.get("last_updated"),
                "licence_evaluated": dates.get("licence_evaluated"),
            },
            "known_limitations": qual.get("known_limitations") or [],
            "coverage": rec.get("coverage"),
            "quality": rec.get("quality"),
            "provider": (rec.get("provenance") or {})
                        .get("original_publisher"),
            "active_releases": rel_count})
    return out


def list_releases(conn, dataset_id: str | None = None) -> list[dict]:
    q = ("SELECT r.release_id, r.release_key, r.status, r.created_at,"
         " r.manifest_sha256,"
         " (SELECT count(*) FROM release_artifacts a"
         "   WHERE a.release_id=r.release_id) AS artifacts"
         " FROM releases r")
    params: list = []
    if dataset_id:
        q += (" JOIN dataset_releases dr ON dr.release_id=r.release_id"
              " WHERE dr.dataset_id=%s")
        params.append(dataset_id)
    q += " ORDER BY r.created_at DESC LIMIT 200"
    rows = conn.execute(q, params).fetchall()
    return [{"release_id": str(r[0]), "release_key": r[1],
             "status": r[2],
             "created_at": r[3].isoformat() if r[3] else None,
             "manifest_sha256": r[4], "artifact_count": r[5]}
            for r in rows]


def get_release(conn, release_key: str) -> dict:
    row = conn.execute(
        "SELECT release_id, release_key, status, created_at,"
        " manifest_sha256 FROM releases WHERE release_key=%s",
        (release_key,)).fetchone()
    if not row:
        raise HTTPException(404, {"error": {"code": "not_found",
                                            "message": "release not found"}})
    arts = conn.execute(
        "SELECT artifact_id, kind, locator, sha256, size_bytes,"
        " record_count FROM release_artifacts WHERE release_id=%s"
        " ORDER BY kind", (row[0],)).fetchall()
    return {"release_id": str(row[0]), "release_key": row[1],
            "status": row[2],
            "created_at": row[3].isoformat() if row[3] else None,
            "manifest_sha256": row[4],
            "artifacts": [{"artifact_id": str(a[0]), "kind": a[1],
                           "sha256": a[3], "size_bytes": a[4],
                           "record_count": a[5],
                           "download_url":
                               f"/v1/data/artifacts/{a[0]}"}
                          for a in arts]}


def download_artifact(conn, artifact_id: str,
                      request_headers: dict) -> Response:
    """Stream a release artifact. Checksum is the stored row (verified
    at publish); this handler does not re-hash or load the whole object."""
    row = conn.execute(
        "SELECT a.kind, a.locator, a.sha256, a.size_bytes,"
        " r.status FROM release_artifacts a"
        " JOIN releases r ON r.release_id=a.release_id"
        " WHERE a.artifact_id=%s", (artifact_id,)).fetchone()
    if not row:
        raise HTTPException(404, {"error": {"code": "not_found",
                                            "message": "artifact not found"}})
    kind, locator, sha, size, rstatus = row
    if rstatus != "active":
        raise HTTPException(409, {"error": {
            "code": "release_not_active",
            "message": f"release status={rstatus}; downloads require "
                       "an active release"}})
    ctype = _artifact_content_type(kind, locator)
    headers = {
        "X-Checksum-Sha256": sha,
        "Cache-Control": "public, max-age=31536000, immutable",
        "X-Artifact-Kind": kind,
        "Accept-Ranges": "bytes",
        "Content-Disposition":
            f'attachment; filename="{kind}-{str(artifact_id)[:8]}"',
    }
    etag = f'"{sha[:32]}"'
    if request_headers.get("if-none-match") == etag \
            or request_headers.get("If-None-Match") == etag:
        return Response(status_code=304, headers=headers)
    headers["ETag"] = etag
    try:
        return _stream_locator(locator, int(size) if size is not None else None,
                               ctype, headers, request_headers)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, {"error": {
            "code": "artifact_unavailable",
            "message": "artifact bytes could not be read"}}) from exc


def _stream_locator(locator: str, size: int | None, ctype: str,
                    headers: dict, request_headers: dict) -> Response:
    if locator.startswith("s3://"):
        store = open_store_from_locator(locator)
        if size is None:
            size = int(store.head(locator)["size"])
        rng = _parse_bytes_range(
            request_headers.get("range") or request_headers.get("Range"),
            size)
        if rng:
            start, end = rng
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
            headers["Content-Length"] = str(end - start + 1)
            status = 206
        else:
            start, end = 0, size - 1
            headers["Content-Length"] = str(size)
            status = 200
        return StreamingResponse(
            _iter_store_range(store, locator, start, end),
            status_code=status, media_type=ctype, headers=headers)
    path = _local_path(locator)
    if not path.is_file():
        raise HTTPException(502, {"error": {
            "code": "artifact_unavailable",
            "message": "artifact bytes could not be read"}})
    return FileResponse(path, media_type=ctype, headers=headers)


def raster_catalogue(conn) -> dict:
    """Raster assets/tilesets summary for /v1/data/raster — mirrors the
    raster service read model without duplicating logic."""
    assets = conn.execute(
        "SELECT asset_key, dataset_id, version, status, attribution,"
        " licence_domains, cog_size_bytes, created_at"
        " FROM raster_assets ORDER BY created_at DESC LIMIT 200"
    ).fetchall()
    tilesets = conn.execute(
        "SELECT tileset_key, generation, status, min_zoom, max_zoom,"
        " created_at FROM raster_tilesets ORDER BY created_at DESC"
        " LIMIT 200").fetchall()
    return {
        "assets": [{"asset_key": a[0], "dataset_id": a[1],
                    "version": a[2], "status": a[3],
                    "attribution": a[4],
                    "licence_domains": list(a[5] or []),
                    "size_bytes": a[6],
                    "created_at": a[7].isoformat() if a[7] else None}
                   for a in assets],
        "tilesets": [{"tileset_key": t[0], "generation": t[1],
                      "status": t[2], "min_zoom": t[3], "max_zoom": t[4],
                      "created_at": t[5].isoformat() if t[5] else None}
                     for t in tilesets],
    }


def coverage(conn) -> dict:
    """Per-family coverage summary (GEO-0011 workstream B).

    Reports what is servable and where. Bounds semantics differ per
    family and are never guessed:
    - vector tiles: bounds come from tile_tilesets.manifest->'bounds',
      the union of tile footprints at the archive's finest zoom
      (tightest honest data-extent proxy, padded to tile edges;
      includes a "zoom" key). NULL means the archive predates bounds
      recording.
    - raster: bounds from the source asset metadata (asset footprint,
      not necessarily tile coverage).
    - routing: bounds from the active graph generation extent.
    - search: global gazetteer — no spatial bound; doc_count only.
    """
    tiles = conn.execute(
        "SELECT tileset_key, matrix_id, min_zoom, max_zoom, tile_count,"
        " manifest->'bounds', manifest->'features_rejected'"
        " FROM tile_tilesets"
        " WHERE status='active' ORDER BY tileset_key").fetchall()
    raster = conn.execute(
        "SELECT t.tileset_key, t.generation, t.min_zoom, t.max_zoom,"
        " t.config->>'format', a.asset_key, a.metadata->'bounds'"
        " FROM raster_tilesets t JOIN raster_assets a"
        " ON a.asset_id = t.asset_id"
        " WHERE t.status='active' ORDER BY t.tileset_key").fetchall()
    route = conn.execute(
        "SELECT status, node_count, edge_count, minx, miny, maxx, maxy"
        " FROM routing_graph_generations WHERE status='active'"
        " ORDER BY created_at DESC LIMIT 1").fetchone()
    search = conn.execute(
        "SELECT status, doc_count FROM search_index_generations"
        " WHERE status='active' ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    vt_list = [{
        "tileset_key": t[0], "matrix": t[1],
        "min_zoom": t[2], "max_zoom": t[3], "tile_count": t[4],
        "bounds": t[5],
        "features_rejected": t[6]} for t in tiles]
    rt_list = [{
        "tileset_key": r[0], "generation": r[1],
        "min_zoom": r[2], "max_zoom": r[3], "format": r[4],
        "asset_key": r[5], "bounds": r[6]} for r in raster]
    route_obj = ({
        "status": route[0], "node_count": route[1],
        "edge_count": route[2],
        "bounds": {"west": route[3], "south": route[4],
                   "east": route[5], "north": route[6]}}
        if route else None)
    search_obj = ({
        "status": search[0], "documents": search[1],
        "scope": "global"} if search else None)

    from ..coverage import classify_coverage_dimensions
    intel = classify_coverage_dimensions(
        vector_tilesets=vt_list,
        raster_tilesets=rt_list,
        routing=route_obj,
        search=search_obj,
    )
    return {
        "vector_tiles": vt_list,
        "raster_tiles": rt_list,
        "routing": route_obj,
        "search": search_obj,
        "states_vocabulary": intel["states_vocabulary"],
        "dimensions": intel["dimensions"],
        "known_gaps": intel["known_gaps"],
    }


def _parse_bbox(bbox) -> dict:
    if isinstance(bbox, dict):
        return {k: float(bbox[k]) for k in
                ("west", "south", "east", "north")}
    w, s, e, n = (float(v) for v in bbox)
    return {"west": w, "south": s, "east": e, "north": n}


def _deg2tile(lon: float, lat: float, zoom: int) -> tuple[int, int]:
    """Web-mercator slippy tile for a lon/lat point."""
    import math
    n = 2 ** zoom
    x = int((lon + 180.0) / 360.0 * n)
    lat = max(-85.05112878, min(85.05112878, lat))
    y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi)
            / 2.0 * n)
    return (min(max(x, 0), n - 1), min(max(y, 0), n - 1))


def _bounds_cells(bounds: dict, zoom: int,
                  cap: int = 500_000) -> set[tuple[int, int]]:
    """All grid cells a lon/lat bounds dict intersects at `zoom`.
    Raises ValueError when the span would exceed `cap` cells — callers
    must pick a coarser zoom rather than silently truncating."""
    if not bounds:
        return set()
    x0, y1 = _deg2tile(bounds["west"], bounds["south"], zoom)
    x1, y0 = _deg2tile(bounds["east"], bounds["north"], zoom)
    # _deg2tile clamps latitude; y0 is the northern (smaller) row
    if x1 < x0:
        x0, x1 = x1, x0
    if y1 < y0:
        y0, y1 = y1, y0
    count = (x1 - x0 + 1) * (y1 - y0 + 1)
    if count > cap:
        raise ValueError(
            f"bounds span {count} cells at zoom {zoom} "
            f"(cap {cap}); use a coarser zoom")
    return {(x, y) for x in range(x0, x1 + 1)
            for y in range(y0, y1 + 1)}


def _family_bounds(conn) -> dict[str, list[dict]]:
    """lon/lat bounds per coverage family, same sources as coverage()."""
    tiles = conn.execute(
        "SELECT manifest->'bounds' FROM tile_tilesets"
        " WHERE status='active'").fetchall()
    raster = conn.execute(
        "SELECT a.metadata->'bounds' FROM raster_tilesets t"
        " JOIN raster_assets a ON a.asset_id = t.asset_id"
        " WHERE t.status='active' AND a.status='published'").fetchall()
    route = conn.execute(
        "SELECT minx, miny, maxx, maxy FROM routing_graph_generations"
        " WHERE status='active' ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    fam = {
        "vector_tiles": [t[0] for t in tiles if t[0]],
        "raster_tiles": [r[0] for r in raster if r[0]],
        "routing": ([{"west": route[0], "south": route[1],
                      "east": route[2], "north": route[3]}]
                    if route else []),
    }
    return {k: [b for b in v if b] for k, v in fam.items()}


def coverage_grid(conn, zoom: int = 4) -> dict:
    """Coverage as a set of web-mercator grid cells per family
    (GEO-0011 M9-D). Computed on the fly from artifact bounds — no
    persistent cell index yet; adequate at pilot scale, flagged for
    the scale work package. Search is global and reported separately.
    """
    if not (0 <= zoom <= 10):
        raise ValueError("zoom must be 0..10")
    fams = _family_bounds(conn)
    out = {}
    for name, bounds_list in fams.items():
        cells = set()
        for b in bounds_list:
            cells |= _bounds_cells(b, zoom)
        out[name] = sorted([x, y] for x, y in cells)
    return {"zoom": zoom, "families": out,
            "cell_counts": {k: len(v) for k, v in out.items()},
            "search": "global"}


def coverage_gaps(conn, bbox, zoom: int = 4,
                  family: str = "vector_tiles") -> dict:
    """Grid cells inside `bbox` (w,s,e,n or dict) NOT covered by the
    given family's union of artifact bounds."""
    b = _parse_bbox(bbox)
    cells = _bounds_cells(b, zoom)
    fams = _family_bounds(conn)
    covered = set()
    for bb in fams.get(family, []):
        covered |= _bounds_cells(bb, zoom)
    gaps = sorted(cells - covered)
    return {"zoom": zoom, "family": family, "bbox": b,
            "cells_in_bbox": len(cells), "covered": len(cells & covered),
            "gaps": [[x, y] for x, y in gaps],
            "gap_count": len(gaps)}


def freshness_report(conn) -> dict:
    """Source freshness summary for /v1/data/freshness (GEO-0011 §12).
    Delegates to meridian.freshness.report — single implementation for
    CLI and API."""
    from .. import freshness
    return freshness.report(conn)


def regions(conn) -> dict:
    """Regional products: each region's ACTIVE release (subset package
    identity + contents) and whether it is current vs its sources."""
    from ..region import registry
    return {"regions": registry.list_regions(conn)}


def region_detail(conn, region_id: str) -> dict:
    from ..region import registry
    for r in registry.list_regions(conn):
        if r["region_id"] == region_id:
            r["releases"] = registry.list_releases(conn, region_id)
            return r
    raise HTTPException(404, {"error": {"code": "not_found",
                                        "message": "region not found"}})


def region_package(conn, region_id: str):
    """Stream the ACTIVE region package. The locator stays server-side;
    integrity is carried in X-Checksum-Sha256 (verified at activation)."""
    from ..region import registry
    from ..storage import _local_path
    rel = registry.active_release(conn, region_id)
    if not rel:
        raise HTTPException(404, {"error": {
            "code": "not_found",
            "message": "region has no active release"}})
    headers = {"X-Checksum-Sha256": rel["package_sha256"],
               "X-Region-Release-Version": str(rel["version"]),
               "Cache-Control": "public, max-age=31536000, immutable",
               "ETag": f'"{rel["package_sha256"]}"'}
    loc = rel["locator"]
    if loc.startswith("s3://"):
        return _stream_locator(
            loc, int(rel["size_bytes"]) if rel.get("size_bytes") is not None
            else None,
            "application/zip", headers, {})
    path = _local_path(loc)
    if not path.is_file() or path.stat().st_size != rel["size_bytes"]:
        raise HTTPException(502, {"error": {
            "code": "artifact_unavailable",
            "message": "package bytes could not be read"}})
    from fastapi.responses import FileResponse
    return FileResponse(path, media_type="application/zip",
                        filename=f"{region_id}.mrregion", headers=headers)
