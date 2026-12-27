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
from datetime import datetime, UTC

from psycopg.types.json import Jsonb

from ..canonical import ids
from ..storage import content_key, read_ref
from . import geom as tgeom
from .matrix import MATRICES, TileMatrix

TILE_SCHEMA_VERSION = "meridian.tile/1.0"
# 1.1: tiles carry `population` (numeric) so the renderer can prioritise
# label collisions; the build version is part of every partition's
# idempotency key, so a rebuild regenerates parts instead of replaying 1.0 ones.
# 1.2: oversized lines/polygons are clipped or rejected with a reason.
# They are never replaced by a centroid point. Partition reads are
# spatial bins (see meridian.tile.spatial). The build version is part of
# every partition idempotency key, so 1.1 parts are not replayed.
# 1.3: canonicalize MVT feature/property key order so TileSpool NDJSON
# round-trips are byte-identical to direct encode (tag dictionary order).
# tile_assemble (workflow) aggregates partition rejection stats into
# tile_tilesets.manifest; partition artifacts are unchanged by that
# accounting — BUILD_VERSION is not bumped for manifest-only fields.
# 1.4: tiles carry GeoNames `feature_code` so label collision can prefer
# settlements (PPLC/PPLA/PPL) over administrative units whose population
# is larger. Partition idempotency keys include BUILD_VERSION.
BUILD_VERSION = "1.4"

# properties allowed into tiles, per entity_class layer. Everything else
# stays out — internal ids, licence internals, raw attrs.
LAYER_PROPERTY_ALLOWLIST = {
    "default": ["name", "name:*", "public_id", "population", "feature_code"],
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
    code = _as_feature_code(props.get("attr:feature_code"))
    if code is not None:
        out["feature_code"] = code
    return out


def _as_feature_code(v):
    """GeoNames-style feature code, or None. Rejects non-strings and
    tokens that are not short ASCII identifiers."""
    if not isinstance(v, str):
        return None
    code = v.strip().upper()
    if not code or len(code) > 10:
        return None
    if not all(ch.isalnum() or ch == "." for ch in code):
        return None
    if not code.isascii():
        return None
    return code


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


def _canonical_mvt_feature(feat: dict) -> dict:
    """Stable key order for MVT tag dictionaries.

    TileSpool NDJSON uses ``sort_keys=True``, which reorders property
    keys relative to in-memory feature dicts. ``mapbox_vector_tile``
    packs tags in iteration order, so unsorted props yield different
    protobuf bytes with identical decoded geometry/properties. Sorting
    makes direct encode and spool round-trip byte-identical for the
    same logical features (activation still requires archive-level
    verification — do not auto-activate).
    """
    out = {}
    for k in sorted(k for k in feat if not str(k).startswith("_")):
        v = feat[k]
        if k == "properties" and isinstance(v, dict):
            out[k] = {pk: v[pk] for pk in sorted(v)}
        else:
            out[k] = v
    return out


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

    def release_source(self, release_id: str) -> dict:
        """Release metadata plus the geojson artifact locator.

        Does not read the artifact body. Callers stream it.
        """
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
        return {"release_id": str(rid), "release_key": rkey,
                "manifest": manifest, "manifest_sha256": msha,
                "geojson_locator": art[0], "geojson_sha256": art[1]}

    # ---------------- geometry placement (no centroid fallback) ----------------

    def _tile_hits(self, matrix: TileMatrix, z: int, bounds,
                   max_tiles: int, owned_range):
        """Tiles covering ``bounds`` inside ``owned_range``, or None when
        that intersection exceeds ``max_tiles``."""
        from .spatial import intersect_ranges
        x0, y0, x1, y1 = matrix.tile_range_for_bbox(z, bounds)
        rng = intersect_ranges((x0, y0, x1, y1), owned_range)
        if rng is None:
            return []
        count = (rng[2] - rng[0] + 1) * (rng[3] - rng[1] + 1)
        if count > max_tiles:
            return None
        return [(x, y) for x in range(rng[0], rng[2] + 1)
                for y in range(rng[1], rng[3] + 1)]

    def place_feature(self, pf, matrix: TileMatrix, z: int, *,
                      max_tiles: int = 4096, owned_range=None,
                      max_vertices: int = 250_000) -> dict:
        """Clip a prepared feature into the tiles it actually covers.

        Lines and polygons keep their geometry type. Zoom-dependent
        simplification runs only to bring a feature under the tile or
        vertex budget. If it still cannot be represented without
        collapsing to a point or exceeding the budget, the feature is
        rejected for this zoom with an explicit reason and no geometry
        is emitted. A centroid is never substituted.

        ``owned_range`` limits emission to the tiles this spatial
        partition owns. An empty intersection is ``status=placed`` with
        no entries (the feature belongs to another partition), not a
        rejection.
        """
        geom = pf.geom_proj
        if geom is None or geom.is_empty:
            return _placement("rejected", "empty_geometry")
        repaired = False
        if not geom.is_valid:
            try:
                from shapely import make_valid
                geom = make_valid(geom)
                repaired = True
            except Exception:
                return _placement("rejected", "invalid_geometry")
            if geom is None or geom.is_empty:
                return _placement("rejected", "invalid_geometry",
                                  repaired=repaired)
        parts = _geometry_parts(geom)
        if not parts:
            return _placement("rejected", "empty_geometry",
                              repaired=repaired)
        entries = []
        clipped = 0
        reasons = []
        simplified = False
        outside = True
        cls = (pf.feature.get("properties") or {}).get(
            "entity_class", "feature")
        for part in parts:
            if _vertex_count(part) > max_vertices:
                part, reduced = _simplify_keep_type(
                    part, matrix, z, steps=1)
                simplified = simplified or reduced
                if part is None or _vertex_count(part) > max_vertices:
                    reasons.append("vertex_budget")
                    outside = False
                    continue
            fitted, reason, did_simp = self._fit_part(
                part, matrix, z, max_tiles, owned_range)
            simplified = simplified or did_simp
            if reason == "outside":
                continue
            outside = False
            if fitted is None:
                reasons.append(reason or "fanout_exceeded")
                continue
            g, hits = fitted
            for x, y in hits:
                piece = tgeom.clip_to_tile(g, matrix, z, x, y)
                if piece is None or piece.is_empty:
                    continue
                if not _same_family(part, piece):
                    reasons.append("collapsed_to_point")
                    continue
                simp = tgeom.simplify_for_zoom(piece, matrix, z)
                if simp.is_empty or not _same_family(part, simp):
                    continue
                q = tgeom.to_mvt_coords(simp, matrix, z, x, y)
                if q.is_empty:
                    continue
                entries.append(((x, y), {
                    "type": "Feature",
                    "geometry": tgeom.geom_to_geojson(q),
                    "properties": _tile_properties(pf.feature, cls),
                    "id": _stable_feature_id(pf.feature),
                    "_layer": cls}))
                clipped += 1
        if entries:
            status = "simplified" if (simplified or repaired) else "placed"
            reason = ("partial:" + ",".join(sorted(set(reasons)))) \
                if reasons else None
            return _placement(status, reason, entries=entries,
                              clipped=clipped, repaired=repaired,
                              simplified=simplified)
        if outside and not reasons:
            return _placement("placed", None, repaired=repaired)
        return _placement("rejected", reasons[0] if reasons
                          else "fanout_exceeded",
                          repaired=repaired, simplified=simplified)

    def _fit_part(self, geom, matrix, z, max_tiles, owned_range):
        """Return ((geom, hits), reason, simplified).

        reason ``outside`` means the part does not meet this partition.
        """
        original_family = _family(geom)
        base = tgeom._SIMPLIFY_PER_ZOOM.get(z, tgeom.DEFAULT_SIMPLIFY)
        simplified = False
        for step in range(6):
            g = geom
            if step:
                try:
                    g = geom.simplify(base * (4 ** step),
                                      preserve_topology=True)
                except Exception:
                    # Simplify can fail on degenerate geometry; keep original.
                    g = geom
                simplified = True
                if g is None or g.is_empty or not _same_family(geom, g):
                    continue
            hits = self._tile_hits(matrix, z, g.bounds, max_tiles,
                                   owned_range)
            if hits is None:
                continue
            if not hits:
                # no tiles in this partition; simplification will not
                # move the feature into it
                if step == 0:
                    return None, "outside", False
                continue
            if _family(g) != original_family:
                continue
            return (g, hits), None, simplified
        return None, "fanout_exceeded", simplified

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
            layers[cls].append(_canonical_mvt_feature(f))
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
                lons.append(lo)
                lats.append(la)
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

            all_tiles: dict[tuple[int, int, int], list[dict]] = {}
            entity_classes = set()
            stats = {"features_prepared": len(prepared),
                     "excluded": len(excluded), "tiles": 0,
                     "features_rejected": 0}
            for z in zs:
                for pf in prepared:
                    placed = self.place_feature(pf, matrix, z)
                    if placed["status"] == "rejected":
                        stats["features_rejected"] += 1
                        continue
                    if placed.get("simplified"):
                        stats["simplified"] = stats.get("simplified", 0) + 1
                    for (x, y), feat in placed["entries"]:
                        cls = feat["_layer"]
                        entity_classes.add(cls)
                        all_tiles.setdefault((z, x, y), []).append(feat)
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
                            "features_rejected": stats["features_rejected"],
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
            manifest_row = {
                "release_key": build_result["release_key"],
                "matrix": mid,
                "zooms": r["zooms"],
                "layers": r.get("layers", []),
                # served-tile footprint for /v1/data/coverage (GEO-0011 B)
                "bounds": r.get("bounds"),
            }
            for field in ("features_seen", "excluded", "clipped",
                          "features_rejected"):
                if field in r:
                    manifest_row[field] = r[field]
            manifest_row.update(build_result.get("build_meta") or {})
            manifest_row.setdefault("build_version", BUILD_VERSION)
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
                 r["tile_count"], Jsonb(manifest_row),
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

    def activate_tileset(self, tileset_key: str, *,
                         rejection_override_reason: str | None = None
                         ) -> dict:
        """Activate a built tileset: verify artifact checksum first."""
        from .rejection_stats import (max_rejection_ratio,
                                      rejection_ratio_from_manifest)
        row = self.conn.execute(
            "SELECT tileset_id, status, pmtiles_locator, pmtiles_sha256,"
            " manifest FROM tile_tilesets WHERE tileset_key=%s",
            (tileset_key,)).fetchone()
        if not row:
            raise TileBuildError(f"tileset {tileset_key} not found")
        tid, status, locator, sha, manifest = row
        manifest = manifest or {}
        if status == "active":
            return {"tileset_key": tileset_key, "status": "active",
                    "idempotent_replay": True}
        if status != "built":
            raise TileBuildError(f"tileset status={status}; only 'built' "
                                 "can activate")
        ratio = rejection_ratio_from_manifest(manifest)
        threshold = max_rejection_ratio()
        if ratio is not None and ratio > threshold:
            if not (rejection_override_reason or "").strip():
                reasons = (manifest.get("features_rejected") or {}
                           ).get("reasons") or {}
                raise TileBuildError(
                    f"tileset {tileset_key} rejection ratio "
                    f"{ratio:.4f} exceeds threshold {threshold:.4f}"
                    f"{f' ({reasons})' if reasons else ''} — "
                    "pass rejection_override_reason to activate anyway")
        import hashlib
        data = read_ref(locator)
        if hashlib.sha256(data).hexdigest() != sha:
            raise TileBuildError("pmtiles artifact checksum mismatch")
        audit_entry = None
        if ratio is not None and ratio > threshold:
            audit_entry = {
                "action": "activate",
                "actor": self.actor,
                "rejection_override": (rejection_override_reason or "").strip(),
                "rejection_ratio": ratio,
                "rejection_threshold": threshold,
                "at": datetime.now(UTC).isoformat(),
            }
        with self.conn.transaction():
            if audit_entry:
                trail = list(manifest.get("activation_audit") or [])
                trail.append(audit_entry)
                manifest = {**manifest, "activation_audit": trail}
                self.conn.execute(
                    "UPDATE tile_tilesets SET manifest=%s WHERE tileset_id=%s",
                    (Jsonb(manifest), tid))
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


def _placement(status, reason, *, entries=None, clipped=0,
               repaired=False, simplified=False) -> dict:
    return {"status": status, "reason": reason,
            "entries": entries or [], "clipped": clipped,
            "repaired": repaired, "simplified": simplified}


def _family(geom) -> str:
    t = geom.geom_type
    if "Polygon" in t:
        return "polygon"
    if "Line" in t or "Ring" in t:
        return "line"
    if "Point" in t:
        return "point"
    return "other"


def _same_family(a, b) -> bool:
    return _family(a) == _family(b)


def _geometry_parts(geom) -> list:
    """Explode collections and multi-geometries so each part is clipped
    on its own bbox. A sibling on the other side of the antimeridian
    must not make this part look world-sized. Emitted pieces keep the
    part's type (Polygon, LineString, Point) — never a substituted point.
    """
    if (geom.geom_type == "GeometryCollection"
            or geom.geom_type.startswith("Multi")):
        out = []
        for g in geom.geoms:
            out.extend(_geometry_parts(g))
        return [g for g in out if g is not None and not g.is_empty]
    return [geom]


def _vertex_count(geom) -> int:
    # Polygon.coords exists as an attribute but raises when read.
    t = geom.geom_type
    if t in ("Point", "MultiPoint", "LineString", "LinearRing"):
        return len(list(geom.coords))
    if t == "Polygon":
        n = len(list(geom.exterior.coords))
        for ring in geom.interiors:
            n += len(list(ring.coords))
        return n
    geoms = getattr(geom, "geoms", None)
    if not geoms:
        return 0
    return sum(_vertex_count(g) for g in geoms)


def _simplify_keep_type(geom, matrix, z, steps=1):
    """Return (geom_or_None, did_simplify). Never returns a point for a
    line or polygon."""
    base = tgeom._SIMPLIFY_PER_ZOOM.get(z, tgeom.DEFAULT_SIMPLIFY)
    current = geom
    changed = False
    for step in range(steps):
        nxt = current.simplify(base * (4 ** step), preserve_topology=True)
        if nxt is None or nxt.is_empty or not _same_family(geom, nxt):
            return (current if changed else None), changed
        current = nxt
        changed = True
    return current, changed


def _stable_feature_id(feat: dict) -> int:
    """Deterministic 64-bit-ish feature id from entity_id (stable across
    rebuilds; not the internal uuid — a hash of public_id/entity_id)."""
    props = feat.get("properties") or {}
    key = str(props.get("entity_id") or props.get("public_id") or "")
    import hashlib
    h = hashlib.sha256(key.encode()).digest()
    return int.from_bytes(h[:8], "big") & 0x7FFFFFFFFFFFFFFF or 1


def pyproj_Transformer_inv(matrix: TileMatrix):
    from .geom import _transformer

    t = _transformer(matrix.proj_crs, matrix.lonlat_crs)
    return t.transform
