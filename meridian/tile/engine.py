"""Vector tile generation engine (GEO-0006 / M4, Workstreams D–F).

Source of truth: an immutable, pinned Meridian RELEASE — never staging
records or live canonical rows. The release's GeoJSON export artifact is
the feature input; its manifest supplies licence composition, versions
and provenance, all copied into the tile-build manifest.

Pipeline per matrix:
    release geojson artifact -> prepare_feature (route/clip/project)
      -> per-zoom tile fan-out -> MVT encode (mapbox_vector_tile)
      -> PMTiles archive (pmtiles.writer) -> object store -> tileset row

Tiles are grouped into layers by entity_class. Property allowlist is
explicit per layer — internal fields never leak into tiles.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from psycopg.types.json import Jsonb

from ..canonical import ids
from ..release.engine import ReleaseError
from ..storage import content_key, read_ref
from . import geom as tgeom
from .matrix import MATRICES, TileMatrix

TILE_SCHEMA_VERSION = "meridian.tile/1.0"
# 1.1: tiles carry `population` (numeric) so the renderer can prioritise
# label collisions; the build version is part of every partition's
# idempotency key, so a rebuild regenerates parts instead of replaying 1.0 ones.
BUILD_VERSION = "1.1"

# properties allowed into tiles, per entity_class layer. Everything else
# stays out — internal ids, licence internals, raw attrs.
LAYER_PROPERTY_ALLOWLIST = {
    "default": ["name", "name:*", "public_id", "population"],
}
# predicate -> tile property name (first match wins per feature)
_NAME_PREDICATES = ("name", "name:en", "label", "title")


def _tile_properties(feat: dict, entity_class: str) -> dict:
    """Build the tile property bag under the versioned allowlist."""
    props = feat.get("properties") or {}
    out = {}
    pub = props.get("public_id")
    if pub:
        out["public_id"] = pub
    # name: first present name-ish assertion
    for k, v in props.items():
        if not k.startswith("attr:"):
            continue
        pred = k[5:]
        if pred in _NAME_PREDICATES and "name" not in out:
            out["name"] = v
    pop = _as_population(props.get("attr:population"))
    if pop is not None:
        out["population"] = pop
    return out


def _as_population(v):
    """Non-negative integer population, or None. Accepts ints, integral
    floats and digit strings; rejects bools, NaN/inf, negatives and text — a
    malformed assertion must not become a bogus label priority."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        if not v.isascii() or not v.isdigit():
            return None
        v = int(v)
    elif isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")) or v != int(v):
            return None
        v = int(v)
    elif not isinstance(v, int):
        return None
    return v if 0 <= v <= 2**53 else None


def _layer_name(entity_class: str) -> str:
    """MVT layer names: [a-zA-Z0-9_-] only."""
    import re
    n = re.sub(r"[^A-Za-z0-9_-]", "_", entity_class or "feature")
    return n[:64] or "feature"


class TileBuildError(Exception):
    pass


class TileBuildService:
    def __init__(self, conn, actor: str = "meridian/tile",
                 store=None):
        self.conn = conn
        self.actor = actor
        self._store = store

    # ---------------- release loading ----------------

    def _release_features(self, release_id: str):
        """Load the pinned release's geojson artifact -> (manifest, feats).
        Verifies artifact sha256 before use."""
        import hashlib
        row = self.conn.execute(
            "SELECT release_id, release_key, status, manifest,"
            " manifest_sha256 FROM releases WHERE release_id=%s",
            (release_id,)).fetchone()
        if not row:
            raise TileBuildError(f"release {release_id} not found")
        rid, rkey, status, manifest, msha = row
        if status not in ("built", "active", "retired"):
            raise TileBuildError(f"release {rid} status={status}")
        art = self.conn.execute(
            "SELECT locator, sha256 FROM release_artifacts"
            " WHERE release_id=%s AND kind='geojson'", (rid,)).fetchone()
        if not art:
            raise TileBuildError(
                f"release {rid} has no geojson artifact — build with "
                "formats=['geojson'] first")
        data = read_ref(art[0])
        if hashlib.sha256(data).hexdigest() != art[1]:
            raise TileBuildError("release geojson artifact checksum "
                                 "mismatch — refusing to tile")
        fc = json.loads(data)
        feats = fc.get("features") or []
        # deterministic order — required for reproducible output
        feats.sort(key=lambda f: (f.get("properties") or {}).get(
            "entity_id") or "")
        return {"release_id": str(rid), "release_key": rkey,
                "manifest": manifest, "manifest_sha256": msha}, feats

    # ---------------- tile fan-out ----------------

    def _tiles_for_feature(self, pf, matrix: TileMatrix, z: int,
                           max_tiles_per_feature: int = 4096):
        """Return [(x,y), ...] tile coords the feature's projected bbox
        overlaps, or None when the bbox spans more than
        ``max_tiles_per_feature`` tiles (callers must record the feature
        as capped — it is NOT silently dropped from stats)."""
        x0, y0, x1, y1 = matrix.tile_range_for_bbox(z, pf.bbox_proj)
        count = (x1 - x0 + 1) * (y1 - y0 + 1)
        if count > max_tiles_per_feature:
            return None
        return [(x, y) for x in range(x0, x1 + 1)
                for y in range(y0, y1 + 1)]

    # ---------------- degraded fan-out fallback ----------------

    def _degraded_point_entry(self, pf, matrix: TileMatrix, z: int):
        """Centroid-point fallback for a feature whose bbox exceeds the
        per-feature tile fan-out cap.

        Returns ((x, y), feature_dict) for the single tile containing the
        projected centroid, or None when no sane position exists. The
        entry is marked ``_degraded`` so manifests/tests can distinguish
        it from real geometry — presence is preserved honestly instead
        of the feature vanishing at high zooms (GEO-0009/F)."""
        try:
            c = pf.geom_proj.centroid
        except Exception:
            return None
        if c.is_empty:
            return None
        x0, y0, _, _ = matrix.tile_range_for_bbox(
            z, (c.x, c.y, c.x, c.y))
        x, y = x0, y0
        q = tgeom.to_mvt_coords(c, matrix, z, x, y)
        if q.is_empty:
            return None
        try:
            qx, qy = q.x, q.y
        except AttributeError:
            return None
        # the centroid must land in/near the tile's extent space — a
        # wildly out-of-range quantized point means the projection put
        # the centroid outside the valid matrix area; drop honestly
        if not (-8192 <= qx <= 8192 and -8192 <= qy <= 8192):
            return None
        cls = (pf.feature.get("properties") or {}).get(
            "entity_class", "feature")
        return (x, y), {
            "type": "Feature",
            "geometry": tgeom.geom_to_geojson(q),
            "properties": _tile_properties(pf.feature, cls),
            "id": _stable_feature_id(pf.feature),
            "_layer": cls, "_degraded": True}

    # ---------------- MVT + PMTiles ----------------

    def _encode_tile(self, features: list[dict]) -> bytes:
        import mapbox_vector_tile as mvt
        # group by layer (entity_class) preserving first-seen order
        layers: dict[str, list] = {}
        order = []
        for f in features:
            cls = (f.get("_layer") or "feature")
            if cls not in layers:
                layers[cls] = []
                order.append(cls)
            layers[cls].append({k: v for k, v in f.items()
                                if not k.startswith("_")})
        mvt_layers = []
        for cls in order:
            mvt_layers.append({
                "name": _layer_name(cls), "version": 2, "extent": 4096,
                "features": layers[cls]})
        return mvt.encode(mvt_layers)

    def _write_pmtiles(self, tiles: dict[tuple[int, int, int], bytes],
                       matrix: TileMatrix, meta: dict,
                       store) -> tuple[str, str, int]:
        """tiles: {(z,x,y): mvt_bytes}. Returns (locator, sha256, count)."""
        import io
        from pmtiles.tile import zxy_to_tileid, TileType, Compression
        from pmtiles.writer import Writer
        buf = io.BytesIO()
        w = Writer(buf)
        # ascending tileid order required for clustered archives
        import gzip
        ordered = sorted(tiles.items(),
                         key=lambda kv: zxy_to_tileid(*kv[0]))
        for (z, x, y), data in ordered:
            # tile_compression=GZIP in the header — store gzipped tiles;
            # mtime=0 keeps output byte-deterministic
            w.write_tile(zxy_to_tileid(z, x, y),
                         gzip.compress(data, mtime=0))
        # bounds in lon/lat e7 for header
        minx, miny, maxx, maxy = matrix.bounds
        header = {
            "version": 3, "tile_compression": Compression.GZIP,
            "tile_type": TileType.MVT,
            "min_zoom": min(z for z, _, _ in tiles) if tiles else 0,
            "max_zoom": max(z for z, _, _ in tiles) if tiles else 0,
            "min_lon_e7": 0, "min_lat_e7": 0,
            "max_lon_e7": 0, "max_lat_e7": 0,
            "center_zoom": (min(z for z, _, _ in tiles)
                            if tiles else 0),
            "center_lon_e7": 0, "center_lat_e7": 0,
        }
        # header bounds: matrix bounds are projected; for webmerc convert
        # corners back to lon/lat; polar matrices advertise their own
        # bounds via metadata (header lon/lat fields are WGS84-only)
        if matrix.matrix_id == "webmerc":
            inv = pyproj_Transformer_inv(matrix)
            lons, lats = [], []
            for px, py in ((minx, miny), (maxx, maxy)):
                lo, la = inv(px, py)
                lons.append(lo); lats.append(la)
            header["min_lon_e7"] = int(min(lons) * 1e7)
            header["max_lon_e7"] = int(max(lons) * 1e7)
            header["min_lat_e7"] = int(min(lats) * 1e7)
            header["max_lat_e7"] = int(max(lats) * 1e7)
            header["center_lon_e7"] = int(sum(lons) / 2 * 1e7)
            header["center_lat_e7"] = int(sum(lats) / 2 * 1e7)
        w.finalize(header, meta)
        data = buf.getvalue()
        ref = store.put(content_key("tilesets", data, "pmtiles"), data,
                        content_type="application/vnd.pmtiles")
        return str(ref), ref.sha256, len(tiles)

    # ---------------- public API ----------------

    def build_tileset(self, release_id: str, matrix_ids=None,
                      zooms=None, tileset_key: str | None = None,
                      store=None) -> dict:
        """Build PMTiles archives for a pinned release.

        matrix_ids: subset of {'webmerc','arctic','antarctic'}
        zooms: {matrix_id: [z,...]} or flat list applied to all
        Returns per-matrix results + tileset registration.
        """
        from ..storage import open_store
        store = store or self._store or open_store()
        matrix_ids = matrix_ids or ["webmerc"]
        rel, feats = self._release_features(release_id)
        manifest = rel["manifest"]
        licence = manifest.get("licence", {})
        domains = licence.get("entity_domains", [])
        # releases are gate-checked at build; defense in depth here
        if "unclassified" in domains:
            raise TileBuildError("release contains unclassified licence "
                                 "domain — cannot tile")

        results = {}
        for mid in matrix_ids:
            matrix = MATRICES[mid]
            zs = (zooms or {}).get(mid) if isinstance(zooms, dict) \
                else zooms
            zs = zs or list(range(matrix.min_zoom, min(matrix.max_zoom, 5)
                                  + 1))
            # prepare features once per matrix
            prepared = []
            excluded = []
            for f in feats:
                pf = tgeom.prepare_feature(f, matrix)
                if pf is None:
                    continue
                if pf.excluded:
                    excluded.append({"entity_id": (f.get("properties") or {})
                                     .get("entity_id"),
                                     "reason": pf.excluded})
                    continue
                prepared.append(pf)

            all_tiles: dict[tuple[int, int, int], dict] = {}
            entity_classes = set()
            stats = {"features_prepared": len(prepared),
                     "excluded": len(excluded), "tiles": 0,
                     "capped_features": 0, "degraded_features": 0}
            for z in zs:
                tile_feats: dict[tuple[int, int, int], list] = {}
                for pf in prepared:
                    hit = self._tiles_for_feature(pf, matrix, z)
                    if hit is None:
                        stats["capped_features"] += 1
                        deg = self._degraded_point_entry(pf, matrix, z)
                        if deg is not None:
                            (dx, dy), dfeat = deg
                            all_tiles.setdefault(
                                (z, dx, dy), []).append(dfeat)
                            stats["degraded_features"] += 1
                        continue
                    for x, y in hit:
                        clipped = tgeom.clip_to_tile(pf.geom_proj, matrix,
                                                     z, x, y)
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
                        entity_classes.add(cls)
                        all_tiles.setdefault((z, x, y), []).append({
                            "type": "Feature",
                            "geometry": tgeom.geom_to_geojson(q),
                            "properties": _tile_properties(pf.feature,
                                                           cls),
                            "id": _stable_feature_id(pf.feature),
                            "_layer": cls})
            stats["tiles"] = len(all_tiles)
            # encode
            mvt_tiles = {k: self._encode_tile(v)
                         for k, v in all_tiles.items()}
            meta = {
                "name": f"meridian-{rel['release_key']}-{mid}",
                "format": "pbf", "type": "overlay",
                "version": TILE_SCHEMA_VERSION,
                "meridian": {
                    "release_id": rel["release_id"],
                    "release_key": rel["release_key"],
                    "matrix": mid, "crs": matrix.crs,
                    "zooms": zs, "build_version": BUILD_VERSION,
                    "geom_prep_version": tgeom.GEOM_PREP_VERSION,
                    "licence_domains": domains,
                    "layers": sorted(entity_classes),
                    "attribution": licence.get("attribution", ""),
                    "tile_count": len(mvt_tiles),
                },
            }
            locator, sha, count = self._write_pmtiles(
                mvt_tiles, matrix, meta, store)
            results[mid] = {"matrix": mid, "locator": locator,
                            "sha256": sha, "tile_count": count,
                            "zooms": zs, "layers": sorted(entity_classes),
                            "features_prepared":
                            stats["features_prepared"],
                            "capped_features": stats["capped_features"],
                            "degraded_features":
                            stats["degraded_features"],
                            "excluded": excluded[:50]}
        return {"release_id": rel["release_id"],
                "release_key": rel["release_key"],
                "manifest_sha256": rel["manifest_sha256"],
                "results": results}

    # ---------------- tileset registry ----------------

    def register_tileset(self, build_result: dict, tileset_key: str | None
                         = None) -> dict:
        """Persist a built tileset (one row per matrix archive)."""
        rows = []
        base = tileset_key or build_result["release_key"]
        for mid, r in build_result["results"].items():
            tid = str(ids.uuid7())
            # deterministic per-matrix key — replays dedup on the unique
            # index; never silently replaces an activated archive
            key = f"{base}-{mid}"
            cur = self.conn.execute(
                "INSERT INTO tile_tilesets (tileset_id, tileset_key,"
                " release_id, matrix_id, min_zoom, max_zoom, status,"
                " pmtiles_locator, pmtiles_sha256, tile_count, manifest,"
                " created_by) VALUES (%s,%s,%s,%s,%s,%s,'built',%s,%s,"
                "%s,%s,%s)"
                " ON CONFLICT (tileset_key) DO NOTHING RETURNING"
                " tileset_id",
                (tid, key,
                 build_result["release_id"], mid, min(r["zooms"]),
                 max(r["zooms"]), r["locator"], r["sha256"],
                 r["tile_count"], Jsonb({"release_key":
                                         build_result["release_key"],
                                         "matrix": mid,
                                         "zooms": r["zooms"],
                                         "layers": r.get("layers", []),
                                         # served-tile footprint for
                                         # /v1/data/coverage (GEO-0011 B)
                                         "bounds": r.get("bounds"),
                                         **(build_result.get(
                                             "build_meta") or {})}),
                 self.actor))
            if cur.fetchone() is None:
                # replay: existing row must describe the SAME archive —
                # a differing sha under one key means nondeterminism
                ex = self.conn.execute(
                    "SELECT tileset_id, pmtiles_sha256, status"
                    " FROM tile_tilesets WHERE tileset_key=%s",
                    (key,)).fetchone()
                if ex[1] != r["sha256"]:
                    raise TileBuildError(
                        f"tileset_key {key} exists with different "
                        f"artifact sha256 — refusing to overwrite")
                tid = str(ex[0])
            rows.append({"tileset_id": tid, "matrix": mid,
                         "tileset_key": key, "locator": r["locator"],
                         "sha256": r["sha256"], "tile_count": r["tile_count"]})
        self.conn.commit()
        return {"release_id": build_result["release_id"], "tilesets": rows}

    def activate_tileset(self, tileset_key: str) -> dict:
        """Activate a built tileset: verify artifact checksum first."""
        row = self.conn.execute(
            "SELECT tileset_id, status, pmtiles_locator, pmtiles_sha256"
            " FROM tile_tilesets WHERE tileset_key=%s",
            (tileset_key,)).fetchone()
        if not row:
            raise TileBuildError(f"tileset {tileset_key} not found")
        tid, status, locator, sha = row
        if status == "active":
            return {"tileset_key": tileset_key, "status": "active",
                    "idempotent_replay": True}
        if status != "built":
            raise TileBuildError(f"tileset status={status}; only 'built' "
                                 "can activate")
        import hashlib
        data = read_ref(locator)
        if hashlib.sha256(data).hexdigest() != sha:
            raise TileBuildError("pmtiles artifact checksum mismatch")
        with self.conn.transaction():
            self.conn.execute(
                "UPDATE tile_tilesets SET status='retired',"
                " retired_at=clock_timestamp() WHERE status='active'"
                " AND matrix_id=(SELECT matrix_id FROM tile_tilesets"
                " WHERE tileset_id=%s)", (tid,))
            self.conn.execute(
                "UPDATE tile_tilesets SET status='active',"
                " activated_at=clock_timestamp() WHERE tileset_id=%s",
                (tid,))
        # conn.transaction() is a savepoint when the caller already holds
        # an open transaction — commit explicitly or the activation is
        # silently rolled back on close()
        self.conn.commit()
        return {"tileset_key": tileset_key, "status": "active"}


def _stable_feature_id(feat: dict) -> int:
    """Deterministic 64-bit-ish feature id from entity_id (stable across
    rebuilds; not the internal uuid — a hash of public_id/entity_id)."""
    props = feat.get("properties") or {}
    key = str(props.get("entity_id") or props.get("public_id") or "")
    import hashlib
    h = hashlib.sha256(key.encode()).digest()
    return int.from_bytes(h[:8], "big") & 0x7FFFFFFFFFFFFFFF or 1


def pyproj_Transformer_inv(matrix: TileMatrix):
    import pyproj
    t = pyproj.Transformer.from_crs(matrix.proj_crs, matrix.lonlat_crs,
                                    always_xy=True)
    return t.transform
