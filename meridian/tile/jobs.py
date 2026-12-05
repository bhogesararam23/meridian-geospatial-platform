"""Tile-build workflows (GEO-0006 / M4, Workstream C).

Decomposition — the build is NOT one monolithic activity:

    tile_build (parent workflow, sequential stages)
      tile_plan     verify pinned release + artifacts, compute the
                    partition matrix (matrix x zoom), submit one child
                    `tile_partition` workflow per unit with a
                    deterministic idempotency key, persist the plan.
      tile_assemble wait for children (bounded poll -> retryable),
                    read verified partition artifacts from the object
                    store, assemble one PMTiles archive per matrix,
                    register tile_tilesets rows (status 'built').
      tile_activate checksum-verify + activate each tileset
                    (retire previous active per matrix).

    tile_partition (child workflow, single stage `encode`)
      encode        recompute prepared geometry for its (release,
                    matrix, zoom) — deterministic — encode MVT tiles,
                    pack a versioned part file, put to object store
                    (content-addressed => crash-safe, dedup on retry).

Any worker can claim any stage; a dead worker's lease expires and the
stage is reclaimed. Partition artifacts are content-addressed, so a
re-run after partial failure reuses completed units — no duplicate
publication side effects (store.put is idempotent; tileset rows are
keyed uniquely and activate is guarded).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import struct
import tempfile
import time

from ..workflow.engine import StageDef
from ..workflow.errors import PermanentError, RetryableError

PART_MAGIC = b"MERPT1\x00"
PART_VERSION = 1
# children get this many assemble-stage retries; each retry polls again
ASSEMBLE_MAX_ATTEMPTS = 60
CHILD_WAIT_S = 45.0
CHILD_POLL_S = 2.0

_WEBMERC_MAX_LAT = 85.05112878


def _webmerc_tile_bounds_deg(z: int, x: int, y: int):
    """XYZ tile -> (west, south, east, north) in degrees (Web Mercator).
    Same math as raster.server._tile_lonlat_bounds."""
    import math
    n = 2 ** z
    west = x / n * 360 - 180
    east = (x + 1) / n * 360 - 180

    def lat(ty):
        return math.degrees(math.atan(math.sinh(math.pi *
                           (1 - 2 * ty / n))))
    return (west, max(lat(y + 1), -_WEBMERC_MAX_LAT),
            east, min(lat(y), _WEBMERC_MAX_LAT))


def _store(ctx):
    from ..storage import open_store
    spec = (ctx.input or {}).get("store_spec")
    return open_store(spec)


def _part_key(release_id: str, matrix_id: str, z: int,
              params_hash: str) -> str:
    return f"tileparts/{release_id}/{matrix_id}/z{z}-{params_hash[:16]}"


def _build_params(release_id: str, matrix_id: str, zooms, geom_v: str,
                  schema_v: str, build_v: str) -> str:
    return hashlib.sha256(json.dumps(
        {"release": release_id, "matrix": matrix_id, "zooms": zooms,
         "geom": geom_v, "schema": schema_v, "build": build_v},
        sort_keys=True).encode()).hexdigest()


# ---------------- parent: plan ----------------

def tile_plan(ctx) -> dict:
    """Verify the pinned release and fan out partition workflows."""
    from ..release.engine import ReleaseError  # noqa: F401  (doc anchor)
    from ..tile.engine import TileBuildService, TileBuildError
    from ..tile import geom as tgeom
    from ..tile.engine import TILE_SCHEMA_VERSION, BUILD_VERSION
    inp = ctx.input or {}
    release_key = inp.get("release_key") or inp.get("release_id")
    if not release_key:
        raise PermanentError("tile_build requires release_key or release_id")
    svc = TileBuildService(ctx.conn, actor=f"tile/{ctx.workflow_id}")
    # resolve release_key-or-id to a release_id, then load + verify
    if _is_uuid(release_key):
        release_id = str(release_key)
    else:
        row = ctx.conn.execute(
            "SELECT release_id FROM releases WHERE release_key=%s",
            (release_key,)).fetchone()
        if not row:
            raise PermanentError(f"release {release_key} not found")
        release_id = str(row[0])
    try:
        rel, feats = svc._release_features(release_id)
    except TileBuildError as exc:
        raise PermanentError(str(exc)) from exc

    matrix_ids = inp.get("matrix_ids") or ["webmerc"]
    from ..tile.matrix import MATRICES
    for m in matrix_ids:
        if m not in MATRICES:
            raise PermanentError(f"unknown matrix {m!r}")
    # per-matrix zoom sets: input zooms may be {matrix: [z..]} or flat
    zoom_map = {}
    zin = inp.get("zooms")
    for m in matrix_ids:
        matrix = MATRICES[m]
        if isinstance(zin, dict):
            zs = zin.get(m) or list(range(matrix.min_zoom,
                                          min(matrix.max_zoom, 5) + 1))
        elif zin:
            zs = list(zin)
        else:
            zs = list(range(matrix.min_zoom,
                            min(matrix.max_zoom, 5) + 1))
        bad = [z for z in zs if not (matrix.min_zoom <= z <= matrix.max_zoom)]
        if bad:
            raise PermanentError(
                f"zooms {bad} outside {m} range "
                f"{matrix.min_zoom}..{matrix.max_zoom}")
        zoom_map[m] = sorted(set(zs))

    partitions = []
    for m in matrix_ids:
        for z in zoom_map[m]:
            partitions.append({"matrix": m, "zoom": z})
    if not partitions:
        raise PermanentError("tile_build produced zero partitions")

    build_key = _build_params(release_id, "*", sorted(
        {z for zs in zoom_map.values() for z in zs}),
        tgeom.GEOM_PREP_VERSION, TILE_SCHEMA_VERSION, BUILD_VERSION)

    children = []
    for p in partitions:
        ph = _build_params(release_id, p["matrix"], [p["zoom"]],
                           tgeom.GEOM_PREP_VERSION, TILE_SCHEMA_VERSION,
                           BUILD_VERSION)
        idem = f"tilepart:{release_id}:{p['matrix']}:{p['zoom']}:{ph[:24]}"
        res = ctx.engine.submit(
            "tile_partition",
            {"release_id": release_id, "release_key": rel["release_key"],
             "matrix_id": p["matrix"], "zoom": p["zoom"],
             "params_hash": ph, "store_spec": inp.get("store_spec"),
             "build_key": build_key},
            idempotency_key=idem,
            correlation_id=ctx.workflow_id)
        children.append({"matrix": p["matrix"], "zoom": p["zoom"],
                         "params_hash": ph,
                         "workflow_id": res["workflow_id"],
                         "idempotency_key": idem,
                         "idempotent_replay": res.get("idempotent_replay")})
    ctx.engine.conn.commit()
    return {"release_id": release_id, "release_key": rel["release_key"],
            "manifest_sha256": rel["manifest_sha256"],
            "partitions": partitions, "children": children,
            "build_key": build_key,
            # optional base key override — a corrected/re-built archive
            # for the same release needs a distinct tileset_key because
            # registration refuses a different sha under an existing key
            "tileset_key": inp.get("tileset_key"),
            "features": len(feats)}


def _is_uuid(s: str) -> bool:
    try:
        import uuid as _u
        _u.UUID(str(s))
        return True
    except Exception:
        return False


# ---------------- child: encode one (matrix, zoom) partition ----------------

def tile_partition_encode(ctx) -> dict:
    """Encode MVT tiles for one (release, matrix, zoom) into a part file.

    Idempotent: part file is content-addressed; identical inputs produce
    identical bytes and the store dedups the put."""
    from ..tile.engine import TileBuildService, TileBuildError, \
        _tile_properties, _layer_name, _stable_feature_id
    from ..tile import geom as tgeom
    from ..tile.matrix import MATRICES
    from ..storage import content_key, read_ref
    import mapbox_vector_tile as mvt

    inp = ctx.input or {}
    release_id = inp.get("release_id")
    mid = inp.get("matrix_id")
    z = int(inp.get("zoom"))
    ph = inp.get("params_hash") or ""
    if not release_id or mid not in MATRICES or z is None:
        raise PermanentError("tile_partition input incomplete")
    matrix = MATRICES[mid]
    if not (matrix.min_zoom <= z <= matrix.max_zoom):
        raise PermanentError(f"zoom {z} outside {mid} range")

    svc = TileBuildService(ctx.conn, actor=f"tile/{ctx.workflow_id}")
    try:
        rel, feats = svc._release_features(release_id)
    except TileBuildError as exc:
        raise PermanentError(str(exc)) from exc

    # prepare + clip + quantize for THIS zoom only
    tile_feats: dict[tuple[int, int], list] = {}
    excluded = 0
    capped = 0
    degraded = 0
    for f in feats:
        pf = tgeom.prepare_feature(f, matrix)
        if pf is None or pf.excluded:
            excluded += pf is not None
            continue
        hits = svc._tiles_for_feature(pf, matrix, z)
        if hits is None:
            capped += 1
            deg = svc._degraded_point_entry(pf, matrix, z)
            if deg is not None:
                (dx, dy), dfeat = deg
                tile_feats.setdefault((dx, dy), []).append(dfeat)
                degraded += 1
            continue
        for x, y in hits:
            clipped = tgeom.clip_to_tile(pf.geom_proj, matrix, z, x, y)
            if clipped is None or clipped.is_empty:
                continue
            simp = tgeom.simplify_for_zoom(clipped, matrix, z)
            if simp.is_empty:
                continue
            q = tgeom.to_mvt_coords(simp, matrix, z, x, y)
            if q.is_empty:
                continue
            cls = (pf.feature.get("properties") or {}).get(
                "entity_class", "feature")
            tile_feats.setdefault((x, y), []).append({
                "type": "Feature",
                "geometry": tgeom.geom_to_geojson(q),
                "properties": _tile_properties(pf.feature, cls),
                "id": _stable_feature_id(pf.feature),
                "_layer": cls})

    # encode per tile; pack part file: magic | u32 count |
    #   repeated u64 tileid | u32 len | mvt bytes
    from pmtiles.tile import zxy_to_tileid
    entries = []
    for (x, y), flist in sorted(tile_feats.items()):
        layers: dict[str, list] = {}
        order = []
        for f in flist:
            cls = f["_layer"]
            if cls not in layers:
                layers[cls] = []
                order.append(cls)
            layers[cls].append({k: v for k, v in f.items()
                                if not k.startswith("_")})
        mvt_layers = [{"name": _layer_name(c), "version": 2,
                       "extent": 4096, "features": layers[c]}
                      for c in order]
        data = mvt.encode(mvt_layers)
        entries.append((zxy_to_tileid(z, x, y), data))
    entries.sort(key=lambda e: e[0])

    buf = bytearray(PART_MAGIC)
    buf += struct.pack("<I", PART_VERSION)
    buf += struct.pack("<Q", len(entries))
    for tid, data in entries:
        buf += struct.pack("<Q", tid)
        buf += struct.pack("<I", len(data))
        buf += data
    part = bytes(buf)

    store = _store(ctx)
    key = _part_key(release_id, mid, z, ph)
    ref = store.put(content_key("tilepart", part, "bin"), part,
                    content_type="application/x-meridian-tilepart")
    return {"matrix": mid, "zoom": z, "params_hash": ph,
            "part_locator": str(ref), "part_sha256": ref.sha256,
            "tile_count": len(entries), "part_bytes": len(part),
            "features_seen": len(feats), "excluded": excluded,
            "capped_features": capped, "degraded_features": degraded,
            "release_id": release_id}


def _decode_part(data: bytes) -> dict[int, bytes]:
    """Decode a MERPT1 partition artifact -> {tile_id: mvt_bytes}.

    Fully bounds-checked: a malformed part must fail loudly, never
    silently truncate tile bytes into the archive."""
    return dict(_iter_part_tiles(data))


def _iter_part_tiles(data: bytes):
    """Yield (tile_id, mvt_bytes) from a MERPT1 artifact in stored
    order (ascending tile_id — parts are packed sorted).

    Streaming: does not materialize the whole partition as a dict,
    so assembly can merge partitions without holding every tile of a
    zoom level in memory at once. Fully bounds-checked."""
    if not data.startswith(PART_MAGIC):
        raise PermanentError("corrupt partition artifact")
    if len(data) < len(PART_MAGIC) + 12:
        raise PermanentError("truncated partition header")
    ver, count = struct.unpack_from("<IQ", data, len(PART_MAGIC))
    if ver != PART_VERSION:
        raise PermanentError(f"unsupported partition version {ver}")
    off = len(PART_MAGIC) + 12
    for _ in range(count):
        if off + 12 > len(data):
            raise PermanentError("truncated partition entry table")
        tid, ln = struct.unpack_from("<QI", data, off)
        off += 12
        if off + ln > len(data):
            raise PermanentError(
                f"partition entry {tid} overruns artifact "
                f"({off}+{ln} > {len(data)})")
        yield tid, data[off:off + ln]
        off += ln
    if off != len(data):
        raise PermanentError("partition artifact has trailing bytes")


def _verified_part_datas(parts: list[dict]):
    """Yield raw bytes of each partition artifact after sha256
    verification against the child's recorded checksum."""
    from ..storage import read_ref
    for p in parts:
        data = read_ref(p["part_locator"])
        if hashlib.sha256(data).hexdigest() != p["part_sha256"]:
            raise PermanentError(
                f"partition artifact checksum mismatch: "
                f"{p['part_locator']}")
        yield data


def _merged_part_tiles(datas):
    """Merge decoded MERPT1 streams into one ascending tile stream.

    Contract (GEO-0011/A):
    - every partition's tiles are retained — nothing is overwritten;
    - input must be ordered so tile_ids are non-decreasing across the
      concatenation (parts sorted by zoom gives this, since pmtiles
      tile_ids grow with zoom depth);
    - a repeated tile_id with IDENTICAL bytes is deduplicated
      (defensive — real partitions are disjoint by zoom);
    - a repeated tile_id with DIFFERENT bytes fails the build;
    - a decreasing tile_id fails the build.
    """
    prev_tid = -1
    prev_mvt: bytes | None = None
    for data in datas:
        for tid, mvt_bytes in _iter_part_tiles(data):
            if tid == prev_tid:
                if mvt_bytes == prev_mvt:
                    continue
                raise PermanentError(
                    f"conflicting tile {tid} across partitions")
            if tid < prev_tid:
                raise PermanentError(
                    "partition stream out of tile_id order")
            prev_tid, prev_mvt = tid, mvt_bytes
            yield tid, mvt_bytes


# ---------------- parent: assemble ----------------

def _child_outputs(ctx, children: list[dict]) -> list[dict]:
    """Fetch each child partition workflow's encode-stage output.

    Returns (done_outputs, pending_count, failed_count)."""
    done, pending, failed = [], 0, 0
    for ch in children:
        row = ctx.conn.execute(
            "SELECT w.status, ws.status, ws.output, ws.error"
            " FROM workflows w"
            " JOIN workflow_stages ws ON ws.workflow_id=w.workflow_id"
            "  AND ws.stage='encode'"
            " WHERE w.idempotency_key=%s", (ch["idempotency_key"],)
        ).fetchone()
        if not row:
            pending += 1
            continue
        wstatus, sstatus, out, err = row
        if sstatus == "completed":
            done.append(out)
        elif sstatus in ("dead", "failed") or wstatus == "failed":
            failed += 1
        else:
            pending += 1
    return done, pending, failed


def tile_assemble(ctx) -> dict:
    """Collect partition artifacts and build the PMTiles archives.

    Archives are built on disk and published with ``put_file`` (bounded
    memory). Temp files are always removed, including on failure and on
    the all-empty-partition path."""
    tmp_paths: list[str] = []
    try:
        return _tile_assemble(ctx, tmp_paths)
    finally:
        for tp in tmp_paths:
            try:
                os.unlink(tp)
            except OSError:
                pass


def _tile_assemble(ctx, tmp_paths: list) -> dict:
    from ..tile.engine import TileBuildService, TileBuildError, \
        TILE_SCHEMA_VERSION, BUILD_VERSION
    from ..tile import geom as tgeom
    from ..tile.matrix import MATRICES
    from ..storage import read_ref, open_store
    from pmtiles.tile import TileType, Compression, tileid_to_zxy
    from pmtiles.writer import Writer
    import hashlib
    import io

    plan = (ctx.prior_outputs or {}).get("tile_plan") or {}
    children = plan.get("children") or []
    release_id = plan.get("release_id")
    if not children or not release_id:
        raise PermanentError("tile_assemble: no tile_plan output")

    done, pending, failed = _child_outputs(ctx, children)
    if failed:
        raise PermanentError(
            f"{failed} partition workflow(s) failed — inspect stage "
            "attempts; completed partitions are reusable")
    if pending:
        # bounded in-stage wait, then reschedule via retryable failure
        deadline = time.monotonic() + CHILD_WAIT_S
        while time.monotonic() < deadline:
            time.sleep(CHILD_POLL_S)
            done, pending, failed = _child_outputs(ctx, children)
            if failed:
                raise PermanentError(
                    f"{failed} partition workflow(s) failed")
            if not pending:
                break
        if pending:
            raise RetryableError(
                f"waiting on {pending} tile partitions")

    # group part outputs by matrix
    by_matrix: dict[str, list[dict]] = {}
    for out in done:
        by_matrix.setdefault(out["matrix"], []).append(out)

    store = _store(ctx)
    svc = TileBuildService(ctx.conn, actor=f"tile/{ctx.workflow_id}")
    # reload release for manifest/licence metadata
    rel_row = ctx.conn.execute(
        "SELECT release_key, manifest, manifest_sha256 FROM releases"
        " WHERE release_id=%s", (release_id,)).fetchone()
    rkey, manifest, msha = rel_row
    licence = (manifest or {}).get("licence", {})
    domains = licence.get("entity_domains", [])

    results = {}
    for mid, parts in by_matrix.items():
        matrix = MATRICES[mid]
        # Merge ALL zoom partitions for this matrix. Partitions are
        # (matrix, zoom) units whose entries are packed in ascending
        # tile_id order, and pmtiles tile_ids are ordered by zoom
        # depth — so writing parts in ascending zoom order yields a
        # globally ascending stream suitable for a clustered archive.
        # Tile payloads are spooled to disk by pmtiles.Writer; only
        # the directory entries stay in memory (O(#tiles), ~tens of
        # bytes each — a documented ceiling for truly global builds).
        ordered = sorted(parts, key=lambda p: (int(p["zoom"]),
                                               p["part_locator"]))
        # bounded memory (GEO-0011 §8.4): the PMTiles writer already
        # spools tile payloads to its own temp file; give it an on-disk
        # sink too and publish via put_file (streaming hash + upload)
        out_f = tempfile.NamedTemporaryFile(
            prefix="mr-assemble-", suffix=".pmtiles", delete=False)
        tmp_paths.append(out_f.name)
        w = Writer(out_f)
        total = 0
        zooms_seen: set[int] = set()
        # union of served tile footprints in lon/lat per zoom (webmerc
        # only — polar matrices have no WGS84 tile mapping). Low-zoom
        # tiles are ancestors spanning huge areas, so the reported
        # bounds use the FINEST zoom's union — the tightest honest
        # data-extent proxy (padded to tile edges). Persisted to
        # tile_tilesets.manifest.bounds for /v1/data/coverage.
        acc_by_z: dict[int, list[float]] = {}
        webmerc = matrix.matrix_id == "webmerc"
        for tid, mvt_bytes in _merged_part_tiles(
                _verified_part_datas(ordered)):
            w.write_tile(tid, gzip.compress(mvt_bytes, mtime=0))
            z2, x2, y2 = tileid_to_zxy(tid)
            zooms_seen.add(z2)
            total += 1
            if webmerc:
                tb = _webmerc_tile_bounds_deg(z2, x2, y2)
                acc = acc_by_z.get(z2)
                acc_by_z[z2] = tb if acc is None else (
                    min(acc[0], tb[0]), min(acc[1], tb[1]),
                    max(acc[2], tb[2]), max(acc[3], tb[3]))
        if total == 0:
            # every partition empty — no archive, no tileset row;
            # metadata must not claim zooms that have no tiles.
            out_f.close()
            continue
        zs = sorted(zooms_seen)
        # write PMTiles (gzipped tiles, deterministic)
        minx, miny, maxx, maxy = matrix.bounds
        header = {
            "version": 3, "tile_compression": Compression.GZIP,
            "tile_type": TileType.MVT,
            "min_zoom": min(zs), "max_zoom": max(zs),
            "min_lon_e7": 0, "min_lat_e7": 0,
            "max_lon_e7": 0, "max_lat_e7": 0,
            "center_zoom": min(zs),
            "center_lon_e7": 0, "center_lat_e7": 0,
        }
        if matrix.matrix_id == "webmerc":
            from ..tile.engine import pyproj_Transformer_inv
            inv = pyproj_Transformer_inv(matrix)
            lons, lats = [], []
            for px, py in ((minx, miny), (maxx, maxy)):
                lo, la = inv(px, py)
                lons.append(lo); lats.append(la)
            header.update({
                "min_lon_e7": int(min(lons) * 1e7),
                "max_lon_e7": int(max(lons) * 1e7),
                "min_lat_e7": int(min(lats) * 1e7),
                "max_lat_e7": int(max(lats) * 1e7),
                "center_lon_e7": int(sum(lons) / 2 * 1e7),
                "center_lat_e7": int(sum(lats) / 2 * 1e7)})
        meta = {
            "name": f"meridian-{rkey}-{mid}", "format": "pbf",
            "type": "overlay", "version": TILE_SCHEMA_VERSION,
            "meridian": {
                "release_id": release_id, "release_key": rkey,
                "matrix": mid, "crs": matrix.crs, "zooms": zs,
                "build_version": BUILD_VERSION,
                "geom_prep_version": tgeom.GEOM_PREP_VERSION,
                "licence_domains": domains,
                "attribution": licence.get("attribution", ""),
                "tile_count": total,
                # NOTE: no workflow/build ids here — the archive must be
                # byte-deterministic for identical inputs. Build lineage
                # lives in the tile_tilesets.manifest row instead.
            },
        }
        w.finalize(header, meta)
        out_f.flush()
        out_f.close()
        ref = store.put_file("tilesets", out_f.name, ext="pmtiles",
                             content_type="application/vnd.pmtiles")
        os.unlink(out_f.name)
        finest = acc_by_z.get(max(zs)) if acc_by_z else None
        bounds = ({"west": finest[0], "south": finest[1],
                   "east": finest[2], "north": finest[3],
                   "zoom": max(zs)}
                  if finest is not None else None)
        results[mid] = {"matrix": mid, "locator": str(ref),
                        "sha256": ref.sha256, "tile_count": total,
                        "zooms": zs, "bounds": bounds}

    build_result = {"release_id": release_id, "release_key": rkey,
                    "manifest_sha256": msha, "results": results,
                    "build_meta": {"build_workflow": ctx.workflow_id,
                                   "build_key": plan.get("build_key")}}
    tilesets = []
    # register_tileset commits; wrap per matrix for partial safety —
    # registration is keyed by unique tileset_key so replays dedup
    for mid, r in results.items():
        tilesets.append({"matrix": mid, "locator": r["locator"],
                         "sha256": r["sha256"],
                         "tile_count": r["tile_count"], "zooms": r["zooms"]})
    ctx.engine.conn.commit()
    # persist via register path but capture keys
    registered = svc.register_tileset(
        build_result, tileset_key=plan.get("tileset_key"))
    return {"release_id": release_id, "release_key": rkey,
            "tilesets": registered["tilesets"],
            "archives": tilesets}


# ---------------- parent: activate ----------------

def tile_activate(ctx) -> dict:
    """Checksum-verify each built tileset artifact and activate it."""
    from ..tile.engine import TileBuildService, TileBuildError
    plan = (ctx.prior_outputs or {}).get("tile_plan") or {}
    assembled = (ctx.prior_outputs or {}).get("tile_assemble") or {}
    tilesets = assembled.get("tilesets") or []
    if not tilesets:
        raise PermanentError("tile_activate: nothing assembled")
    svc = TileBuildService(ctx.conn, actor=f"tile/{ctx.workflow_id}")
    out = []
    for t in tilesets:
        key = t.get("tileset_key") or t.get("key")
        if not key:
            # register_tileset returns tileset_key only when multi-matrix;
            # fall back to deterministic key
            key = f"{plan.get('release_key')}-{t['matrix']}"
        try:
            res = svc.activate_tileset(key)
        except TileBuildError as exc:
            raise PermanentError(str(exc)) from exc
        out.append({"tileset_key": key, **res})
    return {"activated": out}


TILE_PIPELINES = {
    "tile_build": [
        StageDef("tile_plan", tile_plan, max_attempts=3),
        StageDef("tile_assemble", tile_assemble,
                 max_attempts=ASSEMBLE_MAX_ATTEMPTS),
        StageDef("tile_activate", tile_activate, max_attempts=3),
    ],
    "tile_partition": [
        StageDef("encode", tile_partition_encode, max_attempts=3),
    ],
}
