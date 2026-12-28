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
import logging
import os
import struct
import tempfile
import time

from ..workflow.engine import StageDef
from ..workflow.errors import PermanentError, RetryableError

_log = logging.getLogger(__name__)

PART_MAGIC = b"MERPT1\x00"
PART_VERSION = 1
# Bumps the partition idempotency key when the encoder's storage
# changes. Tile bytes are not a function of this tag. Without it, a
# spool or part-writer change silently replays the previous parts.
ENCODE_EPOCH = "disk-spool-1"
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
                  schema_v: str, build_v: str, *, spatial: str = "",
                  cell=None) -> str:
    return hashlib.sha256(json.dumps(
        {"release": release_id, "matrix": matrix_id, "zooms": list(zooms),
         "geom": geom_v, "schema": schema_v, "build": build_v,
         "spatial": spatial, "cell": cell},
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
    # resolve release_key-or-id to a release_id; the body is streamed later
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
        rel = svc.release_source(release_id)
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

    # Registration refuses a different archive sha under an existing
    # tileset_key. A later build of the same release with a different
    # zoom range or BUILD_VERSION therefore needs a distinct base key
    # unless the caller already supplied one.
    tileset_key = inp.get("tileset_key") or _distinct_tileset_base(
        ctx.conn, rel["release_key"], matrix_ids, zoom_map, BUILD_VERSION)

    from .spatial import (INDEX_ZOOM, SPATIAL_SCHEME, SpatialIndexError,
                          index_features, iter_geojson_features, units_for)
    from ..storage import _local_path, read_ref, sha256_file
    import io as _io
    locator = rel["geojson_locator"]
    expected = rel["geojson_sha256"]
    store = _store(ctx)
    try:
        if locator.startswith("s3://"):
            blob = read_ref(locator)
            import hashlib as _hl
            if _hl.sha256(blob).hexdigest() != expected:
                raise PermanentError(
                    "release geojson artifact checksum mismatch — "
                    "refusing to tile")
            indexed = index_features(
                iter_geojson_features(_io.BytesIO(blob)), store,
                matrix_ids, INDEX_ZOOM)
        else:
            path = _local_path(locator)
            digest, _size = sha256_file(path)
            if digest != expected:
                raise PermanentError(
                    "release geojson artifact checksum mismatch — "
                    "refusing to tile")
            with open(path, "rb") as fh:
                indexed = index_features(
                    iter_geojson_features(fh), store, matrix_ids,
                    INDEX_ZOOM)
    except SpatialIndexError as exc:
        raise PermanentError(str(exc)) from exc

    all_zooms = sorted({z for zs in zoom_map.values() for z in zs})
    build_key = _build_params(
        release_id, "*", all_zooms, tgeom.GEOM_PREP_VERSION,
        TILE_SCHEMA_VERSION, BUILD_VERSION, spatial=SPATIAL_SCHEME)

    partitions = []
    children = []
    for m in matrix_ids:
        for unit in units_for(m, zoom_map[m], indexed["bins"], INDEX_ZOOM):
            cell = unit["cell"]
            ph = _build_params(
                release_id, m, unit["zooms"], tgeom.GEOM_PREP_VERSION,
                TILE_SCHEMA_VERSION, BUILD_VERSION, spatial=SPATIAL_SCHEME,
                cell=cell)
            cell_tag = "all" if cell is None else f"{cell[0]}_{cell[1]}"
            zoom_tag = "-".join(str(z) for z in unit["zooms"])
            # Include the parent build_key so a later rebuild of the same
            # release with a different zoom set cannot collide with an
            # earlier partition whose input.build_key differs.
            idem = (f"tilepart:{release_id}:{m}:{zoom_tag}:{cell_tag}:"
                    f"{ph[:24]}:{ENCODE_EPOCH}:{build_key[:16]}")
            res = ctx.engine.submit(
                "tile_partition",
                {"release_id": release_id,
                 "release_key": rel["release_key"],
                 "matrix_id": m, "zoom": unit["zooms"][0],
                 "zooms": unit["zooms"], "cell": cell,
                 "index_zoom": INDEX_ZOOM,
                 "bin_locators": unit["bin_locators"],
                 "params_hash": ph, "store_spec": inp.get("store_spec"),
                 "build_key": build_key},
                idempotency_key=idem,
                correlation_id=ctx.workflow_id)
            part = {"matrix": m, "zoom": unit["zooms"][0],
                    "zooms": unit["zooms"], "cell": cell}
            partitions.append(part)
            children.append({**part, "params_hash": ph,
                             "workflow_id": res["workflow_id"],
                             "idempotency_key": idem,
                             "idempotent_replay": res.get(
                                 "idempotent_replay")})
    if not partitions:
        raise PermanentError("tile_build produced zero partitions")
    ctx.engine.conn.commit()
    return {"release_id": release_id, "release_key": rel["release_key"],
            "manifest_sha256": rel["manifest_sha256"],
            "partitions": partitions, "children": children,
            "build_key": build_key,
            # optional base key override — a corrected/re-built archive
            # for the same release needs a distinct tileset_key because
            # registration refuses a different sha under an existing key
            "tileset_key": tileset_key,
            "features": indexed["features_seen"],
            "bins": len(indexed["bins"]),
            "spatial_scheme": SPATIAL_SCHEME,
            "excluded": indexed["excluded"]}


def _recorded_build_version(manifest) -> str | None:
    if not isinstance(manifest, dict):
        return None
    value = manifest.get("build_version")
    if value is None or value == "":
        return None
    return str(value)


def _distinct_tileset_base(conn, release_key: str, matrix_ids, zoom_map,
                           build_version: str) -> str | None:
    """Return a non-default tileset base when the default key is taken.

    Identical rebuilds keep the default key so content-addressed archives
    replay. A different zoom range or BUILD_VERSION must not reuse a key
    whose registered archive sha would then refuse to change.
    """
    for matrix_id in matrix_ids:
        default_key = f"{release_key}-{matrix_id}"
        existing = conn.execute(
            "SELECT min_zoom, max_zoom, manifest FROM tile_tilesets"
            " WHERE tileset_key=%s", (default_key,)).fetchone()
        if not existing:
            continue
        zmin, zmax = zoom_map[matrix_id][0], zoom_map[matrix_id][-1]
        zoom_differs = (existing[0], existing[1]) != (zmin, zmax)
        recorded = _recorded_build_version(existing[2])
        build_differs = recorded != build_version
        if zoom_differs and build_differs:
            return f"{release_key}-z{zmin}-{zmax}-b{build_version}"
        if zoom_differs:
            return f"{release_key}-z{zmin}-{zmax}"
        if build_differs:
            return f"{release_key}-b{build_version}"
    return None


def _is_uuid(s: str) -> bool:
    try:
        import uuid as _u
        _u.UUID(str(s))
        return True
    except Exception:
        return False


# ---------------- child: encode one (matrix, zoom) partition ----------------

def tile_partition_encode(ctx) -> dict:
    """Encode MVT tiles for one spatial partition into a part file.

    The partition reads its NDJSON bins only (one parent cell, or every
    cell when the zoom is coarser than the index). It does not parse the
    release FeatureCollection. Identical inputs produce identical bytes.
    """
    from collections import Counter
    from ..tile.engine import TileBuildService, _layer_name
    from ..tile import geom as tgeom
    from ..tile.matrix import MATRICES
    from ..tile.spatial import (INDEX_ZOOM, SpatialIndexError,
                                iter_bin_features, owned_tile_range)
    import mapbox_vector_tile as mvt

    inp = ctx.input or {}
    release_id = inp.get("release_id")
    mid = inp.get("matrix_id")
    zooms = inp.get("zooms")
    if not zooms and inp.get("zoom") is not None:
        zooms = [inp.get("zoom")]
    zooms = [int(z) for z in (zooms or [])]
    ph = inp.get("params_hash") or ""
    bins = inp.get("bin_locators") or []
    cell = inp.get("cell")
    index_zoom = int(inp.get("index_zoom") or INDEX_ZOOM)
    if not release_id or mid not in MATRICES or not zooms or not bins:
        raise PermanentError("tile_partition input incomplete")
    matrix = MATRICES[mid]
    for z in zooms:
        if not (matrix.min_zoom <= z <= matrix.max_zoom):
            raise PermanentError(f"zoom {z} outside {mid} range")

    svc = TileBuildService(ctx.conn, actor=f"tile/{ctx.workflow_id}")
    reasons: Counter = Counter()
    excluded = 0
    features_read = 0
    clipped = 0

    from pmtiles.tile import zxy_to_tileid
    from .spool import TileSpool
    import os
    import tempfile
    spool = TileSpool()
    enc_dir = tempfile.mkdtemp(prefix="mr-tileenc-")
    part_path = None
    encoded: list[tuple[int, str]] = []
    try:
        features_read = 0
        for f in iter_bin_features(bins):
            features_read += 1
            pf = tgeom.prepare_feature(f, matrix)
            if pf is None or pf.excluded:
                excluded += pf is not None
                continue
            for z in zooms:
                owned = owned_tile_range(z, cell, index_zoom)
                placed = svc.place_feature(pf, matrix, z, owned_range=owned)
                if placed["status"] == "rejected":
                    reasons[placed["reason"] or "rejected"] += 1
                    continue
                if placed.get("simplified"):
                    reasons["simplified"] += 1
                if placed.get("repaired"):
                    reasons["repaired"] += 1
                clipped += placed["clipped"]
                for (x, y), feat in placed["entries"]:
                    spool.add(z, x, y, feat)
        for (z, x, y), flist in spool.tiles():
            layers: dict[str, list] = {}
            order = []
            for feat in flist:
                cls = feat.get("_layer") or "feature"
                if cls not in layers:
                    layers[cls] = []
                    order.append(cls)
                layers[cls].append({k: v for k, v in feat.items()
                                    if not str(k).startswith("_")})
            mvt_layers = [{"name": _layer_name(c), "version": 2,
                           "extent": 4096, "features": layers[c]}
                          for c in order]
            tid = zxy_to_tileid(z, x, y)
            tpath = os.path.join(enc_dir, f"{tid}.mvt")
            with open(tpath, "wb") as fh:
                fh.write(mvt.encode(mvt_layers))
            encoded.append((tid, tpath))
        fd, part_path = tempfile.mkstemp(prefix="mr-part-", suffix=".bin")
        os.close(fd)
        part_bytes = write_tile_part(part_path, encoded)
        store = _store(ctx)
        ref = store.put_file(
            "tilepart", part_path, ext="bin",
            content_type="application/x-meridian-tilepart")
    except SpatialIndexError as exc:
        raise PermanentError(str(exc)) from exc
    finally:
        spool.cleanup()
        import shutil
        shutil.rmtree(enc_dir, ignore_errors=True)
        if part_path:
            try:
                os.unlink(part_path)
            except OSError:
                pass
    rejected = sum(v for k, v in reasons.items()
                   if k not in ("simplified", "repaired"))
    return {"matrix": mid, "zoom": zooms[0], "zooms": zooms,
            "cell": cell, "params_hash": ph,
            "part_locator": str(ref), "part_sha256": ref.sha256,
            "tile_count": len(encoded), "part_bytes": part_bytes,
            "features_seen": features_read, "excluded": excluded,
            "features_rejected": rejected,
            "clipped": clipped, "geometry": dict(reasons),
            "release_id": release_id}


def write_tile_part(dest: str, tiles: list[tuple[int, str]]) -> int:
    """Pack a MERPT1 part from per-tile files, in tile-id order.

    Each file is read, written, and removed before the next tile is
    read, so the part does not exist a second time as one ``bytes``
    object. Returns the part size.
    """
    ordered = sorted(tiles, key=lambda item: item[0])
    with open(dest, "wb") as out:
        out.write(PART_MAGIC)
        out.write(struct.pack("<I", PART_VERSION))
        out.write(struct.pack("<Q", len(ordered)))
        for tid, path in ordered:
            with open(path, "rb") as fh:
                data = fh.read()
            out.write(struct.pack("<Q", tid))
            out.write(struct.pack("<I", len(data)))
            out.write(data)
            os.unlink(path)
    return os.path.getsize(dest)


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


def _kway_merge_parts(datas):
    """Merge sorted MERPT1 streams that may interleave (spatial parts).

    Each part is ascending by tile id. Parts of the same zoom own
    disjoint tiles; identical bytes for one id are deduplicated and
    conflicting bytes fail the build. Order of ``datas`` does not matter.
    """
    import heapq
    heap = []
    for i, data in enumerate(datas):
        it = _iter_part_tiles(data)
        try:
            tid, mvt_bytes = next(it)
        except StopIteration:
            continue
        heapq.heappush(heap, (tid, i, mvt_bytes, it))
    prev_tid = None
    prev_mvt = None
    while heap:
        tid, i, mvt_bytes, it = heapq.heappop(heap)
        if prev_tid is not None and tid == prev_tid:
            if mvt_bytes != prev_mvt:
                raise PermanentError(
                    f"conflicting tile {tid} across partitions")
        elif prev_tid is not None and tid < prev_tid:
            raise PermanentError("partition stream out of tile_id order")
        else:
            yield tid, mvt_bytes
            prev_tid, prev_mvt = tid, mvt_bytes
        try:
            ntid, nmvt = next(it)
        except StopIteration:
            continue
        if ntid < tid:
            raise PermanentError(
                "partition entry tile_ids decreased inside one part")
        heapq.heappush(heap, (ntid, i, nmvt, it))


# ---------------- parent: assemble ----------------

def _child_outputs(ctx, children: list[dict]) -> tuple[list[dict], int, int]:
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


def _child_in_progress(ctx, children: list[dict]) -> bool:
    """True while some worker holds a live lease on a child partition."""
    return ctx.conn.execute(
        "SELECT EXISTS (SELECT 1 FROM workflows w"
        " JOIN workflow_stages ws ON ws.workflow_id=w.workflow_id"
        "  AND ws.stage='encode'"
        " WHERE w.idempotency_key = ANY(%s) AND ws.status='claimed'"
        "  AND ws.lease_expires_at > clock_timestamp())",
        ([ch["idempotency_key"] for ch in children],)).fetchone()[0]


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
    from ..tile.engine import TileBuildService, TILE_SCHEMA_VERSION, BUILD_VERSION
    from ..tile.rejection_stats import aggregate_partition_accounting
    from ..tile import geom as tgeom
    from ..tile.matrix import MATRICES
    from pmtiles.tile import TileType, Compression, tileid_to_zxy
    from pmtiles.writer import Writer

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
        # Bounded in-stage wait, then reschedule via retryable failure.
        # Wait only while another worker is encoding: when no child is
        # leased, this worker may be the only one able to run them, and
        # waiting here would hold it idle for the whole window.
        deadline = time.monotonic() + CHILD_WAIT_S
        while (time.monotonic() < deadline
               and _child_in_progress(ctx, children)):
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
        accounting = aggregate_partition_accounting(ordered)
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
        import mapbox_vector_tile as mvt
        layer_ids: set[str] = set()
        for tid, mvt_bytes in _kway_merge_parts(
                _verified_part_datas(ordered)):
            w.write_tile(tid, gzip.compress(mvt_bytes, mtime=0))
            decoded_layers = None
            try:
                decoded_layers = mvt.decode(mvt_bytes)
            except Exception as exc:
                # A corrupt tile is caught later by checksum/activation;
                # layer discovery must not invent names.
                _log.warning(
                    "MVT layer discovery skipped tile %s: %s", tid, exc)
            if decoded_layers is not None:
                layer_ids.update(decoded_layers.keys())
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
                lons.append(lo)
                lats.append(la)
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
                "layers": sorted(layer_ids),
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
                        "zooms": zs, "bounds": bounds,
                        "layers": sorted(layer_ids),
                        **accounting}

    build_result = {"release_id": release_id, "release_key": rkey,
                    "manifest_sha256": msha, "results": results,
                    "build_meta": {"build_workflow": ctx.workflow_id,
                                   "build_key": plan.get("build_key"),
                                   "build_version": BUILD_VERSION}}
    tilesets = []
    # register_tileset commits; wrap per matrix for partial safety —
    # registration is keyed by unique tileset_key so replays dedup
    for mid, r in results.items():
        tilesets.append({"matrix": mid, "locator": r["locator"],
                         "sha256": r["sha256"],
                         "tile_count": r["tile_count"], "zooms": r["zooms"]})
    ctx.engine.conn.commit()
    # persist via register path but capture keys
    from ..tile.engine import TileBuildError
    try:
        registered = svc.register_tileset(
            build_result, tileset_key=plan.get("tileset_key"))
    except TileBuildError as exc:
        raise PermanentError(str(exc)) from exc
    return {"release_id": release_id, "release_key": rkey,
            "tilesets": registered["tilesets"],
            "archives": tilesets}


# ---------------- parent: activate ----------------

def tile_activate(ctx) -> dict:
    """Checksum-verify each built tileset artifact and activate it.

    ``skip_activate`` leaves the tileset at ``built``. Use that for a
    candidate archive so the active tileset is not retired before the
    candidate has been checked.
    """
    from ..tile.engine import TileBuildService, TileBuildError
    plan = (ctx.prior_outputs or {}).get("tile_plan") or {}
    assembled = (ctx.prior_outputs or {}).get("tile_assemble") or {}
    tilesets = assembled.get("tilesets") or []
    if (ctx.input or {}).get("skip_activate"):
        return {"activated": [], "skipped": True, "tilesets": tilesets}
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
        override = (ctx.input or {}).get("rejection_override_reason")
        try:
            res = svc.activate_tileset(
                key, rejection_override_reason=override)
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
