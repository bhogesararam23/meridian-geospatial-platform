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
import logging
import math
from datetime import date
from functools import lru_cache

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, FileResponse

from ..db import connect
from ..storage import open_store_from_locator, read_ref
from .matrix import MATRICES
from .view import data_view, tile_sizes

_log = logging.getLogger(__name__)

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
    bounds = _recorded_bounds(matrix, man) or _matrix_lonlat_bounds(matrix)
    view = _archive_view(loc, sha) if matrix_id == "webmerc" else None
    return {
        "tilejson": "3.0.0",
        "tileset_id": key,
        "release_id": str(release_id),
        "matrix": matrix_id,
        "crs": matrix.crs,
        "bounds": bounds,
        **({"center": view[0]} if view else {}),
        "minzoom": zmin, "maxzoom": zmax,
        "format": "pbf",
        "tilejson_metadata": {
            "pmtiles": f"/tiles/{key}/archive.pmtiles",
            "pmtiles_sha256": sha,
            "tile_count": count,
            **({"data_extent": view[1]} if view else {}),
            "meridian": man,
        },
        "attribution": (man or {}).get("licence_domains") and
        "Meridian — see tileset manifest for licence domains" or "Meridian",
        "scheme": "xyz",
        "vector_layers": _vector_layers(man, loc),
    }


def _matrix_lonlat_bounds(matrix) -> list[float]:
    """WGS84 bounds for TileJSON. WebMercator maps directly; polar
    matrices report their claimed latitude band."""
    if matrix.matrix_id == "webmerc":
        return [-180.0, -85.05112878, 180.0, 85.05112878]
    if matrix.matrix_id == "arctic":
        return [-180.0, 60.0, 180.0, 90.0]
    return [-180.0, -90.0, 180.0, -60.0]


def _recorded_bounds(matrix, man) -> list[float] | None:
    """Extent stored in the tileset manifest at build time, if usable."""
    b = (man or {}).get("bounds")
    if matrix.matrix_id != "webmerc" or not isinstance(b, dict):
        return None
    try:
        w, s, e, n = (float(b[k]) for k in ("west", "south", "east", "north"))
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (w, s, e, n)) or w >= e or s >= n:
        return None
    return [w, s, e, n]


@lru_cache(maxsize=256)
def _archive_view(locator: str, sha256: str
                  ) -> tuple[list[float], list[float]] | None:
    """Opening view and main extent of one immutable archive, or None when
    it cannot be read."""
    from ..region.subset import open_pmtiles_bytes
    from ..storage import _local_path
    try:
        if locator.startswith("s3://"):
            from pmtiles.reader import MemorySource
            return data_view(tile_sizes(MemorySource(read_ref(locator))))
        with open(_local_path(locator), "rb") as fh, \
                open_pmtiles_bytes(fh) as get_bytes:
            return data_view(tile_sizes(get_bytes))
    except Exception as exc:
        _log.warning("no opening view for archive %s: %s", sha256[:12], exc)
        return None


def _discover_archive_layers(locator: str) -> list[str]:
    """Read MVT layer ids from a published PMTiles archive.

    Workflow-assembled tilesets historically stored an empty ``layers``
    list. Serving then advertised a synthetic ``feature`` layer that the
    renderer could not match, so polygons never drew. Discovery uses
    actual tile bytes and never invents class names.
    """
    import gzip
    import mapbox_vector_tile as mvt
    from pmtiles.reader import Reader, all_tiles

    from ..region.subset import open_pmtiles_bytes
    from ..storage import _local_path

    found: set[str] = set()
    fh = None
    try:
        if locator.startswith("s3://"):
            from pmtiles.reader import MemorySource
            get_bytes = MemorySource(read_ref(locator))
            Reader(get_bytes)
            tile_iter = all_tiles(get_bytes)
        else:
            path = _local_path(locator)
            fh = open(path, "rb")
            with open_pmtiles_bytes(fh) as get_bytes:
                Reader(get_bytes)
                tile_iter = list(all_tiles(get_bytes))
        for _zxy, payload in tile_iter:
            raw = payload
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            decoded_layers = None
            try:
                decoded_layers = mvt.decode(raw)
            except Exception as exc:
                _log.warning(
                    "MVT layer discovery skipped an undecodable tile: %s",
                    exc)
            if decoded_layers:
                found.update(decoded_layers.keys())
            if found:
                break
    except Exception:
        return []
    finally:
        if fh is not None:
            fh.close()
    return sorted(found)


def _vector_layers(man: dict, locator: str | None = None) -> list[dict]:
    """Layer ids recorded at build time (sanitized entity classes)."""
    import re
    classes = list((man or {}).get("layers") or [])
    if not classes and locator:
        classes = _discover_archive_layers(locator)
    out = []
    for cls in classes:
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
    # full GET — stream for local files, read+verify for remote.
    # S3 objects are content-addressed and checksum-verified at
    # activation; the buffered full-body path re-verifies sha256 before
    # serving. Range requests cannot be hash-verified per request and
    # rely on that activation-time check plus TLS transport integrity.
    if loc.startswith("s3://"):
        data = read_ref(loc)
        if hashlib.sha256(data).hexdigest() != sha:
            raise HTTPException(500, "artifact integrity check failed")
        return Response(data, media_type="application/vnd.pmtiles",
                        headers=headers)
    if loc.startswith("file://") or not loc.startswith("s3://"):
        from ..storage import _local_path
        p = _local_path(loc)
        if not p.is_file():
            raise HTTPException(404, "artifact missing")
        return FileResponse(str(p), media_type="application/vnd.pmtiles",
                            headers={k: v for k, v in headers.items()
                                     if k != "Content-Type"})


def _object_size(loc: str) -> int:
    if loc.startswith("s3://"):
        store = open_store_from_locator(loc)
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

    Uses PostGIS over EXACTLY the geometry_version_ids in the release
    manifest — canonical rows may have moved on; the release did not.
    Quarantined/invalid geometries are excluded. The ``layer`` path
    segment is accepted for URL compatibility; output mirrors the
    static tileset's layer-per-entity_class structure and property
    allowlist (GEO-0009/F parity)."""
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
        for _eid, st in (manifest.get("canonical_state") or {}).items():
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
        # Parity with the static pipeline (GEO-0009/F): emit one MVT
        # layer per sanitized entity_class and the same property
        # allowlist (public_id + first name-ish assertion). Rows come
        # back as GeoJSON in tile-extent space and are encoded with the
        # same mapbox_vector_tile path the build uses.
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
          SELECT b.entity_id, e.entity_class, e.public_id,
                 ST_Intersection(ST_Transform(b.g4326, 3857),
                   ST_MakeEnvelope(%s,%s,%s,%s,3857)) AS geom
          FROM band b
          JOIN entities e ON e.entity_id = b.entity_id
          WHERE b.g4326 IS NOT NULL AND NOT ST_IsEmpty(b.g4326)
        ),
        tilespace AS (
          SELECT entity_id, entity_class, public_id,
                 ST_Affine(geom,
                   %s::float8, 0.0, 0.0,
                   %s::float8,
                   %s::float8, %s::float8) AS geom
          FROM clipped
          WHERE geom IS NOT NULL AND NOT ST_IsEmpty(geom)
        )
        SELECT entity_class, public_id, entity_id,
               ST_AsGeoJSON(geom) AS gj
        FROM (SELECT * FROM tilespace LIMIT %s) q
        """
        params = (gvids, tb[0] - 50, tb[1] - 50, tb[2] + 50, tb[3] + 50,
                  scale, -scale, -tb[0] * scale, tb[3] * scale, limit)
        try:
            rows = conn.execute(sql, params).fetchall()
        except Exception as exc:
            raise HTTPException(500, f"tile query failed: {exc}") from exc
        if not rows:
            return Response(b"", media_type="application/x-protobuf",
                            headers={"Cache-Control": "public, max-age=300",
                                     "ETag": f'"dyn-{release_key}-{z}-{x}-{y}"',
                                     "X-Release": release_key})
        data = _encode_dynamic_mvt(conn, rows)
        return Response(data, media_type="application/x-protobuf",
                        headers={
                            "Cache-Control": "public, max-age=300",
                            "ETag": f'"dyn-{release_key}-{z}-{x}-{y}"',
                            "X-Release": release_key})
    finally:
        conn.close()


def _assertion_attr_bag(attr_rows) -> dict[str, dict]:
    """entity_id -> {predicate: raw value} mirroring the release export.

    ``attr_rows`` are (subject_id, predicate, value) tuples already
    ordered by ``assertion_id`` — the same ordering the GeoJSON export
    uses when it builds ``attr:<predicate>`` feature properties. A later
    assertion for the same predicate overwrites the earlier value while
    keeping the first-insertion position, exactly like the export's
    ``props[f"attr:{pred}"] = value`` loop.
    """
    attrs: dict[str, dict] = {}
    for sid, pred, val in attr_rows:
        attrs.setdefault(str(sid), {})[pred] = val
    return attrs


def _dynamic_tile_properties(entity_class, public_id, entity_id,
                             attr_rows) -> tuple[dict, int]:
    """(tile properties, stable feature id) with archive parity.

    Rebuilds the same ``properties`` bag the release GeoJSON export
    produces (``entity_id``/``entity_class``/``public_id`` plus one
    ``attr:<predicate>`` key per assertion) and runs it through the
    versioned archive allowlist ``_tile_properties`` — so the dynamic
    endpoint emits exactly the properties a built archive would
    (``public_id``, first name-ish ``name``, ``population``) with the
    same first-match/last-wins semantics and the same stable feature
    id. Property keys are sorted to match ``_canonical_mvt_feature``.
    """
    from .engine import _stable_feature_id, _tile_properties

    props = {"entity_id": str(entity_id),
             "entity_class": entity_class,
             "public_id": public_id}
    props.update({f"attr:{p}": v for p, v in attr_rows.items()})
    out = _tile_properties({"properties": props},
                           entity_class or "feature")
    out = {k: out[k] for k in sorted(out)}
    fid = _stable_feature_id({"properties": props})
    return out, fid


def _encode_dynamic_mvt(conn, rows) -> bytes:
    """Encode dynamic tile rows into MVT bytes with static parity:
    one layer per sanitized entity_class, properties limited to the
    versioned allowlist via the shared ``_tile_properties`` helper, and
    the same deterministic feature ids as the build pipeline."""
    import mapbox_vector_tile as mvt
    from .engine import _layer_name, _NAME_PREDICATES

    eids = sorted({str(r[2]) for r in rows})
    # Same assertion set the release export turns into tile properties:
    # every name-ish predicate plus population and feature_code. ORDER BY
    # assertion_id matches the export's canonical ordering so first-name
    # match and last-wins-per-predicate selection are identical to archives.
    preds = list(_NAME_PREDICATES) + ["population", "feature_code"]
    attr_rows = conn.execute(
        "SELECT subject_id, predicate, value FROM assertions"
        " WHERE subject_type='entity' AND subject_id = ANY(%s::text[])"
        " AND predicate = ANY(%s) AND status='current'"
        " AND superseded_at IS NULL ORDER BY assertion_id",
        (eids, preds)).fetchall()
    attrs = _assertion_attr_bag(attr_rows)

    layers: dict[str, list] = {}
    order: list[str] = []
    for entity_class, public_id, entity_id, gj in rows:
        eid = str(entity_id)
        props, fid = _dynamic_tile_properties(
            entity_class, public_id, eid, attrs.get(eid) or {})
        cls = _layer_name(entity_class or "feature")
        if cls not in layers:
            layers[cls] = []
            order.append(cls)
        layers[cls].append({
            "type": "Feature",
            "geometry": json.loads(gj),
            "properties": props,
            "id": fid})
    mvt_layers = [{"name": c, "version": 2, "extent": 4096,
                   "features": layers[c]} for c in order]
    return mvt.encode(mvt_layers)
