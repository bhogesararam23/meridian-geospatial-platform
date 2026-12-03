"""Tile serving (GEO-0006 / M4, Workstream G).

Two paths, both pinned to published artifacts only:

- Static: PMTiles archives served with HTTP Range support (206),
  ETag = sha256, immutable Cache-Control. The pmtiles JS client does
  range reads; the server never loads whole archives per request.
- Dynamic: release-pinned MVT via PostGIS ST_AsMVT over the exact
  geometry_version_ids recorded in the release manifest — never live
  canonical rows, never staging.

Run:  uvicorn meridian.tile.server:app --port 8787
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse, FileResponse

from ..db import connect
from ..storage import open_store_from_locator, read_ref
from .matrix import MATRICES

app = FastAPI(title="Meridian Tile Server", version="0.1.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"],
    allow_methods=["GET", "HEAD", "OPTIONS"],
    allow_headers=["Range", "If-None-Match", "If-Modified-Since"],
    expose_headers=["ETag", "Content-Length", "Accept-Ranges",
                    "Content-Range"],
)

MAX_RANGE_BYTES = 32 * 1024 * 1024  # refuse absurd ranges


def _tileset_row(tileset_key: str):
    conn = connect()
    try:
        return conn.execute(
            "SELECT tileset_id, tileset_key, release_id, matrix_id,"
            " min_zoom, max_zoom, status, pmtiles_locator, pmtiles_sha256,"
            " tile_count, manifest FROM tile_tilesets"
            " WHERE tileset_key=%s", (tileset_key,)).fetchone()
    finally:
        conn.close()


def _active_tileset(matrix_id: str):
    conn = connect()
    try:
        return conn.execute(
            "SELECT tileset_key FROM tile_tilesets WHERE matrix_id=%s"
            " AND status='active' ORDER BY activated_at DESC LIMIT 1",
            (matrix_id,)).fetchone()
    finally:
        conn.close()


@app.get("/health")
def health():
    return {"ok": True, "service": "meridian-tile"}


@app.get("/tiles")
def list_tilesets():
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT tileset_key, release_id, matrix_id, min_zoom, max_zoom,"
            " status, tile_count, pmtiles_sha256, manifest"
            " FROM tile_tilesets ORDER BY created_at DESC").fetchall()
        return {"tilesets": [
            {"tileset_key": r[0], "release_id": str(r[1]),
             "matrix": r[2], "min_zoom": r[3], "max_zoom": r[4],
             "status": r[5], "tile_count": r[6], "sha256": r[7],
             "manifest": r[8]} for r in rows]}
    finally:
        conn.close()


@app.get("/tiles/{tileset_key}/tilejson.json")
def tilejson(tileset_key: str):
    row = _tileset_row(tileset_key)
    if not row:
        raise HTTPException(404, "tileset not found")
    _, key, release_id, matrix_id, zmin, zmax, status, loc, sha, count, man = row
    matrix = MATRICES[matrix_id]
    bounds = _matrix_lonlat_bounds(matrix)
    return {
        "tilejson": "3.0.0",
        "tileset_id": key,
        "release_id": str(release_id),
        "matrix": matrix_id,
        "crs": matrix.crs,
        "bounds": bounds,
        "minzoom": zmin, "maxzoom": zmax,
        "format": "pbf",
        "tilejson_metadata": {
            "pmtiles": f"/tiles/{key}/archive.pmtiles",
            "pmtiles_sha256": sha,
            "tile_count": count,
            "meridian": man,
        },
        "attribution": (man or {}).get("licence_domains") and
        "Meridian — see tileset manifest for licence domains" or "Meridian",
        "scheme": "xyz",
        "vector_layers": _vector_layers(man),
    }


def _matrix_lonlat_bounds(matrix) -> list[float]:
    """WGS84 bounds for TileJSON. WebMercator maps directly; polar
    matrices report their claimed latitude band."""
    if matrix.matrix_id == "webmerc":
        return [-180.0, -85.05112878, 180.0, 85.05112878]
    if matrix.matrix_id == "arctic":
        return [-180.0, 60.0, 180.0, 90.0]
    return [-180.0, -90.0, 180.0, -60.0]


def _vector_layers(man: dict) -> list[dict]:
    """Layer ids recorded at build time (sanitized entity classes)."""
    import re
    out = []
    for cls in (man or {}).get("layers") or []:
        n = re.sub(r"[^A-Za-z0-9_-]", "_", cls)[:64] or "feature"
        out.append({"id": n, "fields": {"name": "string",
                                       "public_id": "string"}})
    if not out:
        out.append({"id": "feature", "fields": {"name": "string",
                                                "public_id": "string"}})
    return out


@app.get("/tiles/{tileset_key}/archive.pmtiles")
@app.head("/tiles/{tileset_key}/archive.pmtiles")
async def pmtiles_archive(tileset_key: str, request: Request):
    """Serve the PMTiles archive with HTTP Range support.

    Reads via the storage abstraction — works for s3:// and file://
    locators. Range requests are served from a bounded in-memory slice;
    the whole archive is never required in memory (we read the needed
    byte range from the store; local files use os.pread-style seek)."""
    row = _tileset_row(tileset_key)
    if not row:
        raise HTTPException(404, "tileset not found")
    loc, sha = row[7], row[8]
    size = _object_size(loc)
    etag = f'"{sha[:16]}"'
    headers = {
        "Accept-Ranges": "bytes",
        "ETag": etag,
        "Cache-Control": "public, max-age=31536000, immutable",
        "Content-Type": "application/vnd.pmtiles",
    }
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)

    range_header = request.headers.get("range")
    if range_header:
        m = _parse_range(range_header, size)
        if m is None:
            return Response(status_code=416, headers={
                **headers, "Content-Range": f"bytes */{size}"})
        start, end = m
        if end - start + 1 > MAX_RANGE_BYTES:
            raise HTTPException(413, "range too large")
        data = _read_range(loc, start, end)
        return Response(data, status_code=206, headers={
            **headers, "Content-Range": f"bytes {start}-{end}/{size}",
            "Content-Length": str(end - start + 1)})
    # full GET — stream for local files, read for remote
    if loc.startswith("file://") or not loc.startswith("s3://"):
        from ..storage import _local_path
        p = _local_path(loc)
        if not p.is_file():
            raise HTTPException(404, "artifact missing")
        return FileResponse(str(p), media_type="application/vnd.pmtiles",
                            headers={k: v for k, v in headers.items()
                                     if k != "Content-Type"})
    data = read_ref(loc)
    return Response(data, media_type="application/vnd.pmtiles",
                    headers=headers)


def _object_size(loc: str) -> int:
    if loc.startswith("s3://"):
        store = open_store_from_locator(loc)
        # size via head of the object key
        key = loc[5:].split("/", 1)[1] if "/" in loc[5:] else ""
        h = store.head(loc)
        return int(h["size"] or 0)
    from ..storage import _local_path
    p = _local_path(loc)
    if not p.is_file():
        raise HTTPException(404, "artifact missing")
    return p.stat().st_size


def _read_range(loc: str, start: int, end: int) -> bytes:
    if loc.startswith("s3://"):
        store = open_store_from_locator(loc)
        return store.get_range(loc, start, end)
    from ..storage import _local_path
    p = _local_path(loc)
    with open(p, "rb") as fh:
        fh.seek(start)
        return fh.read(end - start + 1)


def _parse_range(header: str, size: int):
    """Parse 'bytes=start-end' / 'bytes=start-' / 'bytes=-suffix'."""
    if not header.startswith("bytes="):
        return None
    spec = header[6:].split(",")[0].strip()
    if "-" not in spec:
        return None
    a, _, b = spec.partition("-")
    try:
        if a == "":
            n = int(b)
            if n <= 0:
                return None  # 'bytes=-0' is not a valid suffix range
            start = max(0, size - n)
            return (start, size - 1)
        start = int(a)
        end = int(b) if b else size - 1
        end = min(end, size - 1)
        if start > end or start >= size:
            return None
        return (start, end)
    except ValueError:
        return None


# ---------------- dynamic release-pinned MVT ----------------

@app.get("/dynamic/{release_key}/{layer}/{z}/{x}/{y}.mvt")
def dynamic_tile(release_key: str, layer: str, z: int, x: int, y: int,
                 release_id: str | None = None,
                 limit: int = Query(50_000, ge=1, le=200_000)):
    """Dynamic MVT from a pinned release's recorded geometry versions.

    Uses PostGIS ST_AsMVT over EXACTLY the geometry_version_ids in the
    release manifest — canonical rows may have moved on; the release did
    not. Quarantined/invalid geometries are excluded."""
    conn = connect()
    try:
        row = conn.execute(
            "SELECT release_id, manifest, status FROM releases"
            " WHERE release_key=%s", (release_key,)).fetchone()
        if not row:
            raise HTTPException(404, "release not found")
        rid, manifest, status = row
        if status not in ("built", "active", "retired"):
            raise HTTPException(409, f"release status={status}")
        # gather geometry version ids from manifest canonical_state —
        # mirror the release export rule: ONE geometry per entity, the
        # 'valid' version whose [valid_from, valid_to) window covers
        # today, else the newest valid one. Emitting every listed version
        # would double-draw entities with concurrent valid geometries.
        today = date.today().isoformat()
        gvids = []
        for eid, st in (manifest.get("canonical_state") or {}).items():
            cands = [g for g in st.get("geometry_versions", [])
                     if g.get("validity") == "valid"]
            chosen = None
            for g in sorted(cands, key=lambda x: x.get("valid_from") or "",
                            reverse=True):
                vf, vt = g.get("valid_from"), g.get("valid_to")
                if (vf is None or vf <= today) and \
                        (vt is None or vt > today):
                    chosen = g
                    break
            if chosen is None and cands:
                chosen = max(cands,
                             key=lambda x: x.get("valid_from") or "")
            if chosen is not None:
                gvids.append(chosen["geometry_version_id"])
        gvids = sorted(set(gvids))
        if not gvids:
            return Response(b"", media_type="application/x-protobuf",
                            headers={"Cache-Control": "no-store"})
        if not (0 <= z <= 14 and 0 <= x < 2 ** z and 0 <= y < 2 ** z):
            raise HTTPException(400, "tile coords out of range")
        matrix = MATRICES["webmerc"]
        tb = matrix.tile_bounds(z, x, y)
        res = matrix.resolution(z)
        # MVT coords: origin TOP-left, y DOWN, extent units.
        # x' = (x - minx) * scale ; y' = (maxy - y) * scale
        scale = matrix.extent / matrix.tile_px / res
        sql = """
        WITH src AS (
          SELECT gv.entity_id, gv.geom
          FROM geometry_versions gv
          WHERE gv.geometry_version_id = ANY(%s::uuid[])
            AND gv.validity = 'valid'
        ),
        band AS (
          -- Web Mercator cannot represent |lat| -> 90 (PROJ errors);
          -- clip to the valid latitude band in 4326 BEFORE transforming
          SELECT entity_id,
                 ST_Intersection(geom::geometry,
                   ST_MakeEnvelope(-180,-85.05112878,180,85.05112878,
                                   4326)) AS g4326
          FROM src
        ),
        clipped AS (
          SELECT entity_id::text AS entity_id,
                 ST_Intersection(ST_Transform(g4326, 3857),
                   ST_MakeEnvelope(%s,%s,%s,%s,3857)) AS geom
          FROM band
          WHERE g4326 IS NOT NULL AND NOT ST_IsEmpty(g4326)
        ),
        tilespace AS (
          SELECT entity_id,
                 ST_Affine(geom,
                   %s::float8, 0.0, 0.0,
                   %s::float8,
                   %s::float8, %s::float8) AS geom
          FROM clipped
          WHERE geom IS NOT NULL AND NOT ST_IsEmpty(geom)
        )
        SELECT ST_AsMVT(q, %s, 4096, 'geom')
        FROM (SELECT * FROM tilespace LIMIT %s) q
        """
        params = (gvids, tb[0] - 50, tb[1] - 50, tb[2] + 50, tb[3] + 50,
                  scale, -scale, -tb[0] * scale, tb[3] * scale, layer,
                  limit)
        try:
            mvt_bytes = conn.execute(sql, params).fetchone()
        except Exception as exc:
            raise HTTPException(500, f"tile query failed: {exc}")
        data = mvt_bytes[0] if mvt_bytes and mvt_bytes[0] else b""
        return Response(bytes(data), media_type="application/x-protobuf",
                        headers={
                            "Cache-Control": "public, max-age=300",
                            "ETag": f'"dyn-{release_key}-{z}-{x}-{y}"',
                            "X-Release": release_key})
    finally:
        conn.close()
