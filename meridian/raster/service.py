"""Raster asset service (GEO-0009 / M7, Workstreams D–G).

Owns the raster asset lifecycle:

    source file/URL -> inspect -> COG conversion -> checksum ->
    immutable object-store put -> raster_assets row (validated) ->
    raster_tilesets config -> activate

Invariants:
- Published assets are immutable: a new version is a new row.
- All outputs are content-addressed in the object store.
- Clients never supply arbitrary URLs to the tile server — only
  registered asset locators are resolved (SSRF boundary).
- Remote sources use GDAL /vsicurl/ range access; nothing is fully
  downloaded unless it is small enough for a bounded buffer.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from psycopg.types.json import Jsonb

from ..canonical import ids
from ..storage import content_key, open_store, read_ref
from . import cog as rcog
from .model import (RASTER_METADATA_SCHEMA_VERSION, RasterMetadataError,
                    KNOWN_COLORMAPS, KNOWN_RESAMPLING, KNOWN_TILE_FORMATS,
                    software_versions, validate_raster_metadata)

MAX_INGEST_BYTES = 8 * 1024 ** 3        # 8 GiB input ceiling
MAX_COG_PIXELS = 2 ** 33                # ~8.6 GPx sanity bound
ALLOWED_REMOTE_SCHEMES = ("https://", "http://")


class RasterError(Exception):
    pass


def _sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def gdal_path_for_source(src: str) -> str:
    """Resolve an operator-supplied source to a GDAL-openable path.

    - /vsicurl/…, /vsis3/…, /vsicurl? already-GDAL paths pass through
    - https?:// URLs -> /vsicurl/<url> (range reads)
    - file paths and file:// URIs -> local path
    """
    if src.startswith(("/vsicurl/", "/vsis3/", "/vsizip/", "/vsigzip/")):
        return src
    if src.startswith(ALLOWED_REMOTE_SCHEMES):
        return "/vsicurl/" + src
    if src.startswith("file://"):
        from ..storage import _local_path
        return str(_local_path(src))
    return src


def gdal_path_for_locator(locator: str) -> str:
    """Resolve a stored object locator to a GDAL path for tile reads.

    - file:// / plain paths -> local path
    - s3://bucket/key -> /vsicurl/<endpoint>/bucket/key when
      MERIDIAN_S3_ENDPOINT is set (S3mock/localstack), else
      /vsicurl/https://<bucket>.s3.<region>.amazonaws.com/<key>
    """
    if locator.startswith(("/vsicurl/", "/vsis3/")):
        return locator
    if locator.startswith("s3://"):
        rest = locator[5:]
        bucket, _, key = rest.partition("/")
        prefix = os.environ.get("MERIDIAN_S3_PREFIX", "")
        if prefix and not key.startswith(prefix):
            key = f"{prefix}/{key}"
        endpoint = os.environ.get("MERIDIAN_S3_ENDPOINT")
        if endpoint:
            return f"/vsicurl/{endpoint.rstrip('/')}/{bucket}/{key}"
        region = os.environ.get("MERIDIAN_S3_REGION", "us-east-1")
        return (f"/vsicurl/https://{bucket}.s3.{region}.amazonaws.com/"
                f"{key}")
    if locator.startswith("file://"):
        from ..storage import _local_path
        return str(_local_path(locator))
    return locator


def build_metadata(path: str, *, acquired_at: str | None = None,
                   source: dict | None = None,
                   processing_params: dict | None = None,
                   extra: dict | None = None) -> dict:
    """Inspect a raster and build a schema-valid metadata document."""
    info = rcog.inspect(path)
    if info["width"] * info["height"] > MAX_COG_PIXELS:
        raise RasterError(
            f"raster too large: {info['width']}x{info['height']} exceeds "
            f"{MAX_COG_PIXELS} px safety bound")
    if info["band_count"] > 64:
        raise RasterError(f"too many bands: {info['band_count']}")
    t = info["transform"]
    bands = []
    for i, name in enumerate(info["descriptions"], start=1):
        b = {"name": name, "data_type": info["dtypes"][i - 1],
             "nodata": info["nodata"]}
        unit = info["units"].get(str(i))
        if unit:
            b["unit"] = unit
        bands.append(b)
    meta = {
        "schema_version": RASTER_METADATA_SCHEMA_VERSION,
        "title": Path(path.split("?")[0]).stem,
        "bounds": _bounds_to_lonlat(info, path),
        "crs": info["crs"],
        "crs_epsg": info["crs_epsg"],
        "axis_order": "lon_lat" if info["crs_epsg"] == 4326 else "xy",
        "width": info["width"], "height": info["height"],
        "band_count": info["band_count"], "bands": bands,
        "data_type": info["data_type"], "nodata": info["nodata"],
        "pixel_size": info["pixel_size"], "transform": t,
        "overviews": sorted({o for ovs in info["overviews"].values()
                             for o in ovs}),
        "acquired_at": acquired_at or datetime.now(
            timezone.utc).isoformat(),
        "processing": {"software": "meridian-raster",
                       "version": "1.0",
                       "parameters": processing_params or {},
                       "rasterio": software_versions()},
        "source": source or {},
        "block_shapes": info["block_shapes"],
        "compression": info.get("compression"),
        "interleave": info.get("interleave"),
    }
    if extra:
        meta.update(extra)
    return validate_raster_metadata(meta)


def _bounds_to_lonlat(info: dict, path: str) -> dict:
    """Bounds in WGS84 lon/lat. EPSG:4326 datasets are used directly
    (axis order normalized to lon,lat); other CRSs are reprojected."""
    b = info["bounds"]
    if info["crs_epsg"] == 4326:
        return {"west": b["west"], "south": b["south"],
                "east": b["east"], "north": b["north"]}
    import rasterio.warp
    west, south, east, north = rasterio.warp.transform_bounds(
        info["crs"], "EPSG:4326", b["west"], b["south"],
        b["east"], b["north"], densify_pts=21)
    return {"west": west, "south": south, "east": east, "north": north}


class RasterService:
    def __init__(self, conn, actor: str = "meridian/raster",
                 store=None):
        self.conn = conn
        self.actor = actor
        self._store = store

    # ---------------- ingestion ----------------

    def ingest(self, source: str, *, dataset_id: str, asset_key: str,
               version: int = 1, licence_domains=None, attribution=None,
               acquired_at=None, source_meta=None,
               processing_params=None, extra_meta=None,
               convert_cog: bool = True) -> dict:
        """Ingest a raster source into an immutable validated asset.

        ``source`` may be a local path, file:// URI, https?:// URL
        (range-read via /vsicurl/), or an existing GDAL /vsi path.
        Remote https URLs are operator-supplied only — never client input.
        """
        store = self._store or open_store()
        gpath = gdal_path_for_source(source)
        size = _remote_size(gpath) if gpath.startswith("/vsicurl/") \
            else Path(gpath).stat().st_size
        if size and size > MAX_INGEST_BYTES:
            raise RasterError(
                f"source too large: {size} bytes > {MAX_INGEST_BYTES}")

        # inspect the ORIGINAL first (bounds/metadata), then convert
        meta = build_metadata(
            gpath, acquired_at=acquired_at, source=source_meta,
            processing_params=processing_params, extra=extra_meta)
        meta["source"] = {**(source_meta or {}),
                          "original_locator": source}

        with tempfile.TemporaryDirectory(prefix="meridian-raster-") as td:
            if convert_cog and not _is_probably_cog(gpath):
                cog_path = str(Path(td) / "out.tif")
                rep = rcog.convert_to_cog(gpath, cog_path)
                if not rep["ok"]:
                    raise RasterError(
                        "COG conversion failed validation: "
                        + "; ".join(f"{c['name']}={c['detail']}"
                                    for c in rep["checks"]
                                    if not c["ok"]))
                in_path = cog_path
            else:
                in_path = gpath if not gpath.startswith("/vsicurl/") \
                    else _download_bounded(gpath, td)
            data = _read_all_local(in_path)
            sha = hashlib.sha256(data).hexdigest()
            ref = store.put(content_key("raster", data, "tif"), data,
                            content_type="image/tiff; "
                                         "application=geotiff; "
                                         "profile=cloud-optimized")
        return self._register_asset(
            asset_key=asset_key, dataset_id=dataset_id, version=version,
            locator=str(ref), sha256=ref.sha256, size_bytes=len(data),
            metadata=meta, licence_domains=licence_domains,
            attribution=attribution)

    def _register_asset(self, *, asset_key, dataset_id, version,
                        locator, sha256, size_bytes, metadata,
                        licence_domains, attribution) -> dict:
        aid = str(ids.uuid7())
        cur = self.conn.execute(
            "INSERT INTO raster_assets (asset_id, asset_key, dataset_id,"
            " version, status, cog_locator, cog_sha256, cog_size_bytes,"
            " metadata, licence_domains, attribution, created_by)"
            " VALUES (%s,%s,%s,%s,'validated',%s,%s,%s,%s,%s,%s,%s)"
            " ON CONFLICT (asset_key, version) DO NOTHING"
            " RETURNING asset_id",
            (aid, asset_key, dataset_id, version, locator, sha256,
             size_bytes, Jsonb(metadata),
             list(licence_domains or []), attribution, self.actor))
        row = cur.fetchone()
        if row is None:
            # idempotent replay: same key+version must describe the SAME
            # bytes — a differing sha means nondeterministic input
            ex = self.conn.execute(
                "SELECT asset_id, cog_sha256, status FROM raster_assets"
                " WHERE asset_key=%s AND version=%s",
                (asset_key, version)).fetchone()
            if ex[1] != sha256:
                raise RasterError(
                    f"raster asset {asset_key}/v{version} exists with "
                    "different sha256 — refusing to overwrite")
            aid = str(ex[0])
        self.conn.commit()
        return {"asset_id": aid, "asset_key": asset_key,
                "version": version, "status": "validated",
                "sha256": sha256, "size_bytes": size_bytes,
                "metadata": metadata}

    # ---------------- tilesets ----------------

    def register_tileset(self, asset_id: str, tileset_key: str,
                         config: dict, min_zoom: int, max_zoom: int,
                         generation: int = 1) -> dict:
        """Register a serving configuration over a validated/published
        asset. ``config``: {bands:[1,2,3], resampling, colormap,
        format: png|webp|terrarium, tile_size}."""
        cfg = dict(config or {})
        cfg.setdefault("format", "png")
        cfg.setdefault("resampling", "nearest")
        cfg.setdefault("tile_size", 256)
        if cfg["format"] not in KNOWN_TILE_FORMATS:
            raise RasterError(
                f"unsupported tile format {cfg['format']!r}; "
                f"expected one of {KNOWN_TILE_FORMATS}")
        if cfg["resampling"] not in KNOWN_RESAMPLING:
            raise RasterError(
                f"unsupported resampling {cfg['resampling']!r}; "
                f"expected one of {KNOWN_RESAMPLING}")
        if cfg.get("colormap") is not None \
                and cfg["colormap"] not in KNOWN_COLORMAPS:
            raise RasterError(
                f"unknown colormap {cfg['colormap']!r}; "
                f"expected one of {KNOWN_COLORMAPS}")
        try:
            ts = int(cfg["tile_size"])
        except (TypeError, ValueError):
            raise RasterError("tile_size must be an integer")
        if not (64 <= ts <= 1024):
            raise RasterError("tile_size must be within 64..1024")
        cfg["tile_size"] = ts
        asset = self._asset_row(asset_id)
        if asset["status"] not in ("validated", "published", "retired"):
            raise RasterError(f"asset status={asset['status']}")
        band_count = int((asset["metadata"] or {}).get("band_count") or 0)
        bands = cfg.get("bands")
        if bands is not None:
            if not isinstance(bands, list) or not bands \
                    or not all(isinstance(b, int) and not isinstance(b, bool)
                               for b in bands):
                raise RasterError("bands must be a non-empty int list")
            bad = [b for b in bands if b < 1 or b > band_count]
            if bad:
                raise RasterError(
                    f"band index(es) {bad} outside 1..{band_count}")
            if cfg["format"] == "terrarium" and len(bands) != 1:
                raise RasterError(
                    "terrarium encoding requires exactly one band")
        tid = str(ids.uuid7())
        cur = self.conn.execute(
            "INSERT INTO raster_tilesets (tileset_id, tileset_key,"
            " asset_id, generation, config, min_zoom, max_zoom, status,"
            " manifest, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,'built',"
            " %s,%s) ON CONFLICT (tileset_key, generation) DO NOTHING"
            " RETURNING tileset_id",
            (tid, tileset_key, asset_id, generation, Jsonb(cfg),
             min_zoom, max_zoom,
             Jsonb({"asset_key": asset["asset_key"],
                    "dataset_id": asset["dataset_id"],
                    "config": cfg}), self.actor))
        row = cur.fetchone()
        if row is None:
            ex = self.conn.execute(
                "SELECT tileset_id, status FROM raster_tilesets"
                " WHERE tileset_key=%s AND generation=%s",
                (tileset_key, generation)).fetchone()
            if not ex:
                raise RasterError("tileset replay lookup failed")
            tid = str(ex[0])
        self.conn.commit()
        return {"tileset_id": tid, "tileset_key": tileset_key,
                "generation": generation, "status": "built"}

    def activate_tileset(self, tileset_key: str,
                         generation: int = 1) -> dict:
        """Verify the asset checksum then activate (retires any active
        tileset for the same asset)."""
        row = self.conn.execute(
            "SELECT t.tileset_id, t.status, t.asset_id,"
            " a.cog_locator, a.cog_sha256"
            " FROM raster_tilesets t JOIN raster_assets a"
            "  ON a.asset_id=t.asset_id"
            " WHERE t.tileset_key=%s AND t.generation=%s",
            (tileset_key, generation)).fetchone()
        if not row:
            raise RasterError(f"tileset {tileset_key} not found")
        tid, status, aid, locator, sha = row
        if status == "active":
            return {"tileset_key": tileset_key, "status": "active",
                    "idempotent_replay": True}
        if status != "built":
            raise RasterError(f"tileset status={status}")
        data = read_ref(locator)
        if hashlib.sha256(data).hexdigest() != sha:
            raise RasterError("raster asset checksum mismatch")
        with self.conn.transaction():
            self.conn.execute(
                "UPDATE raster_tilesets SET status='retired',"
                " retired_at=clock_timestamp() WHERE status='active'"
                " AND asset_id=%s", (aid,))
            self.conn.execute(
                "UPDATE raster_tilesets SET status='active',"
                " activated_at=clock_timestamp() WHERE tileset_id=%s",
                (tid,))
            self.conn.execute(
                "UPDATE raster_assets SET status='published',"
                " published_at=clock_timestamp() WHERE asset_id=%s"
                " AND status='validated'", (aid,))
        self.conn.commit()
        return {"tileset_key": tileset_key, "status": "active"}

    def publish_asset(self, asset_id: str) -> dict:
        """Mark a validated asset published (without a tileset — e.g.
        for STAC/download-only assets)."""
        cur = self.conn.execute(
            "UPDATE raster_assets SET status='published',"
            " published_at=clock_timestamp() WHERE asset_id=%s"
            " AND status='validated' RETURNING asset_id", (asset_id,))
        if not cur.fetchone():
            raise RasterError("asset not in 'validated' state")
        self.conn.commit()
        return {"asset_id": asset_id, "status": "published"}

    # ---------------- reads ----------------

    def _asset_row(self, asset_id: str):
        r = self.conn.execute(
            "SELECT asset_id, asset_key, dataset_id, collection_id,"
            " version, status, cog_locator, cog_sha256, cog_size_bytes,"
            " metadata, licence_domains, attribution, created_at"
            " FROM raster_assets WHERE asset_id=%s",
            (asset_id,)).fetchone()
        if not r:
            raise RasterError(f"raster asset {asset_id} not found")
        return {"asset_id": str(r[0]), "asset_key": r[1],
                "dataset_id": r[2], "collection_id": r[3],
                "version": r[4], "status": r[5], "cog_locator": r[6],
                "cog_sha256": r[7], "cog_size_bytes": r[8],
                "metadata": r[9], "licence_domains": list(r[10] or []),
                "attribution": r[11], "created_at": r[12]}

    def get_asset(self, asset_id: str) -> dict:
        return self._asset_row(asset_id)

    def list_assets(self, status: str | None = None) -> list[dict]:
        q = ("SELECT asset_id FROM raster_assets"
             + (" WHERE status=%s" if status else "")
             + " ORDER BY created_at DESC")
        rows = self.conn.execute(
            q, (status,) if status else ()).fetchall()
        return [self._asset_row(str(r[0])) for r in rows]

    def list_tilesets(self, status: str | None = None) -> list[dict]:
        q = ("SELECT t.tileset_key, t.generation, t.asset_id, t.config,"
             " t.min_zoom, t.max_zoom, t.status, t.manifest,"
             " a.attribution"
             " FROM raster_tilesets t JOIN raster_assets a"
             "  ON a.asset_id=t.asset_id"
             + (" WHERE t.status=%s" if status else "")
             + " ORDER BY t.created_at DESC")
        rows = self.conn.execute(
            q, (status,) if status else ()).fetchall()
        return [{"tileset_key": r[0], "generation": r[1],
                 "asset_id": str(r[2]), "config": r[3],
                 "min_zoom": r[4], "max_zoom": r[5], "status": r[6],
                 "manifest": r[7], "attribution": r[8]}
                for r in rows]

    def get_tileset(self, tileset_key: str,
                    generation: int | None = None) -> dict:
        q = ("SELECT t.tileset_id, t.tileset_key, t.generation,"
             " t.asset_id, t.config, t.min_zoom, t.max_zoom, t.status,"
             " t.manifest, a.cog_locator, a.cog_sha256, a.metadata,"
             " a.licence_domains, a.attribution"
             " FROM raster_tilesets t JOIN raster_assets a"
             "  ON a.asset_id=t.asset_id WHERE t.tileset_key=%s")
        params = [tileset_key]
        if generation is not None:
            q += " AND t.generation=%s"
            params.append(generation)
        q += " ORDER BY (t.status='active') DESC, t.generation DESC" \
             " LIMIT 1"
        r = self.conn.execute(q, params).fetchone()
        if not r:
            raise RasterError(f"tileset {tileset_key} not found")
        return {"tileset_id": str(r[0]), "tileset_key": r[1],
                "generation": r[2], "asset_id": str(r[3]),
                "config": r[4], "min_zoom": r[5], "max_zoom": r[6],
                "status": r[7], "manifest": r[8], "cog_locator": r[9],
                "cog_sha256": r[10], "metadata": r[11],
                "licence_domains": list(r[12] or []),
                "attribution": r[13]}


def _remote_size(gpath: str) -> int | None:
    """Best-effort FILE size for /vsicurl/https paths via HTTP HEAD;
    falls back to uncompressed pixel estimate only when HEAD fails.
    The pixel estimate undercounts compressed sources, so it is a
    last resort — callers must treat None as 'unknown, proceed'."""
    if gpath.startswith("/vsicurl/http"):
        url = gpath[len("/vsicurl/"):]
        try:
            import urllib.request
            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req, timeout=15) as resp:
                cl = resp.headers.get("Content-Length")
                if cl and cl.isdigit():
                    return int(cl)
        except Exception:
            pass
    try:
        import rasterio
        with rasterio.open(gpath) as ds:
            return int(ds.width * ds.height * len(ds.dtypes))
    except Exception:
        return None


def _is_probably_cog(path: str) -> bool:
    """True when the source already looks COG-structured (tiled +
    overviews) so conversion can be skipped. Remote paths are always
    converted into a local COG for stable pinning."""
    if path.startswith("/vsicurl/"):
        return False
    try:
        rep = rcog.validate_cog(path)
        return rep["ok"]
    except Exception:
        return False


def _download_bounded(gpath: str, td: str) -> str:
    """Copy a remote COG window-source to a bounded local temp file.
    Only used when conversion is skipped for a remote source — the
    full object is fetched, so callers must have size-checked first."""
    import shutil
    import subprocess
    # rasterio can't 'download'; use GDAL translate via /vsicurl -> GTiff
    out = str(Path(td) / "src.tif")
    import rasterio
    with rasterio.open(gpath) as src:
        profile = src.profile.copy()
        profile.update(driver="GTiff", tiled=True, blockxsize=512,
                       blockysize=512, compress="deflate")
        with rasterio.open(out, "w", **profile) as dst:
            for i in range(1, src.count + 1):
                dst.write(src.read(i), i)
    return out


def _read_all_local(path: str) -> bytes:
    if path.startswith("/vsicurl/") or path.startswith("/vsi"):
        raise RasterError("cannot read remote source as bytes — "
                          "convert_to_cog must run first")
    return Path(path).read_bytes()
