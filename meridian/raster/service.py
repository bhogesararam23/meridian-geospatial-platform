"""Raster asset service (GEO-0009 / M7, Workstreams D–G).

Owns the raster asset lifecycle:

    source file/URL -> rights/SSRF admission -> archive snapshot ->
    inspect -> COG conversion -> checksum ->
    immutable object-store put -> raster_assets row (validated) ->
    raster_tilesets config -> activate

Invariants:
- Published assets are immutable: a new version is a new row.
- All outputs are content-addressed in the object store.
- Clients never supply arbitrary URLs to the tile server — only
  registered asset locators are resolved (SSRF boundary).
- Ingest never opens unvalidated remote URLs via /vsicurl/; remotes
  are fetched through acquire.downloader (pinned-IP + urlsafety) into
  the immutable archive first (issue #29).
- Object-store publish and any local raster materialization stream by
  windows/chunks — never hold the whole COG as one bytes object (issue #30).
"""
from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from datetime import datetime, UTC
from pathlib import Path

from psycopg.types.json import Jsonb

from ..acquire.engine import DATASETS_DIR, load_card
from ..acquire.policy import PolicyDenied, require_eligible
from ..acquire.urlsafety import UrlSafetyError
from ..archive.store import ArchiveStore
from ..canonical import ids
from ..storage import open_store, read_ref
from . import cog as rcog
from .model import (RASTER_METADATA_SCHEMA_VERSION,
                    KNOWN_COLORMAPS, KNOWN_RESAMPLING, KNOWN_TILE_FORMATS,
                    software_versions, validate_raster_metadata)

MAX_INGEST_BYTES = 8 * 1024 ** 3        # 8 GiB input ceiling
MAX_COG_PIXELS = 2 ** 33                # ~8.6 GPx sanity bound
ALLOWED_REMOTE_SCHEMES = ("https://", "http://")
DEFAULT_ARCHIVE_ROOT = "data/archive"
COG_CONTENT_TYPE = ("image/tiff; application=geotiff; "
                    "profile=cloud-optimized")
# Default copy window when source block size is missing/unusable.
_DOWNLOAD_BLOCK = 512


class RasterError(Exception):
    pass


def resolve_raster_rights(card: dict, *, licence_domains,
                          attribution) -> dict:
    """Derive licence_domains/attribution from the dataset card.

    Caller may only narrow ``licence_domains`` to a subset of the card's
    ``licence_domain`` — never widen or launder into another domain.
    Attribution defaults to the card; an explicit caller value is kept
    (derivative workflows often need 'Contains modified …' text).
    """
    card_domain = card.get("licence_domain")
    if not isinstance(card_domain, str) or not card_domain:
        raise RasterError("dataset card missing licence_domain")
    if licence_domains is None:
        domains = [card_domain]
    else:
        domains = list(licence_domains)
        unknown = [d for d in domains if d != card_domain]
        if unknown:
            raise RasterError(
                f"licence_domains {domains!r} widen beyond card "
                f"licence_domain={card_domain!r}")
    lic = card.get("licence") or {}
    card_attr = lic.get("attribution") or card.get("attribution")
    if attribution is None:
        attribution = card_attr
    return {"licence_domains": domains, "attribution": attribution}


def _normalize_fetch_url(source: str) -> str:
    """Map an ingest source to a fetchable URL or local path string."""
    src = (source or "").strip()
    if not src:
        raise RasterError("ingest source is empty")
    # Unwrap GDAL VSI wrappers so urlsafety/downloader see the real URL.
    for prefix in ("/vsicurl/", "/vsis3/"):
        if src.startswith(prefix):
            return src[len(prefix):]
    if src.startswith("/vsicurl?"):
        raise RasterError(
            "parameterized /vsicurl paths are not admitted for ingest")
    if src.startswith(("/vsizip/", "/vsigzip/")):
        raise RasterError(
            f"GDAL virtual path {src.split('/', 2)[1]!r} is not admitted; "
            "pass an https URL or local path")
    return src


def admit_raster_source(
        source: str, *, dataset_id: str, archive: ArchiveStore,
        opener=None, resolver=None, allow_http: bool = False,
        max_bytes: int = MAX_INGEST_BYTES) -> dict:
    """Fetch ``source`` through urlsafety + pinned-IP downloader into archive.

    Local paths are archived via ``file://`` (always allowed for snapshotting).
    Remote http(s) URLs require SSRF validation; ``allow_http`` defaults off.
    Returns ``{path, sha256, size_bytes, final_url, original_source}``.
    """
    from ..acquire import downloader

    original = source
    fetch = _normalize_fetch_url(source)
    meta = {"dataset_id": dataset_id, "role": "raster_source",
            "original_source": original}

    try:
        if fetch.startswith(("https://", "http://")):
            result = downloader.download(
                fetch, archive, allow_http=allow_http, allow_file=False,
                max_bytes=max_bytes, opener=opener, resolver=resolver,
                meta=meta)
        else:
            # Local path or file:// — snapshot into the immutable archive.
            if fetch.startswith("file://"):
                file_url = fetch
            else:
                path = Path(fetch)
                if not path.is_file():
                    raise RasterError(f"source file not found: {fetch}")
                size = path.stat().st_size
                if size > max_bytes:
                    raise RasterError(
                        f"source too large: {size} bytes > {max_bytes}")
                file_url = path.resolve().as_uri()
            result = downloader.download(
                file_url, archive, allow_file=True, max_bytes=max_bytes,
                meta=meta)
    except UrlSafetyError:
        raise
    except downloader.DownloadTooLarge as exc:
        raise RasterError(str(exc)) from exc
    except downloader.DownloadError as exc:
        raise RasterError(f"raster source fetch failed: {exc}") from exc

    path = result.get("path")
    sha = result.get("sha256")
    size = result.get("size_bytes")
    if not path or not sha or size is None:
        raise RasterError("archive did not return path/sha256/size_bytes")
    if size > max_bytes:
        raise RasterError(
            f"source too large: {size} bytes > {max_bytes}")
    return {
        "path": str(path),
        "sha256": sha,
        "size_bytes": int(size),
        "final_url": result.get("final_url") or fetch,
        "original_source": original,
        "deduplicated": bool(result.get("deduplicated")),
    }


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
            UTC).isoformat(),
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
                 store=None, datasets_dir=None, archive_root=None):
        self.conn = conn
        self.actor = actor
        self._store = store
        self._datasets_dir = datasets_dir
        self._archive_root = archive_root

    # ---------------- ingestion ----------------

    def ingest(self, source: str, *, dataset_id: str, asset_key: str,
               version: int = 1, licence_domains=None, attribution=None,
               acquired_at=None, source_meta=None,
               processing_params=None, extra_meta=None,
               convert_cog: bool = True,
               datasets_dir=None, archive_root=None,
               opener=None, resolver=None, allow_http: bool = False,
               max_bytes: int | None = None) -> dict:
        """Ingest a raster source into an immutable validated asset.

        Rights/SSRF gate (issue #29):
        - resolves the dataset card and refuses unless acquisition-eligible
        - ``licence_domains`` / attribution derive from the card (narrow only)
        - remote sources are fetched via ``acquire.downloader`` into the
          immutable archive; GDAL reads only the archived local copy
        """
        store = self._store or open_store()
        ds_dir = datasets_dir or self._datasets_dir or DATASETS_DIR
        arc_root = archive_root or self._archive_root or DEFAULT_ARCHIVE_ROOT
        cap = MAX_INGEST_BYTES if max_bytes is None else int(max_bytes)

        try:
            card = load_card(ds_dir, dataset_id)
            require_eligible(card)
        except PolicyDenied as exc:
            raise RasterError(str(exc)) from exc
        except Exception as exc:
            # AcquisitionError / missing card — fail closed
            from ..acquire.engine import AcquisitionError
            if isinstance(exc, AcquisitionError):
                raise RasterError(str(exc)) from exc
            raise

        rights = resolve_raster_rights(
            card, licence_domains=licence_domains, attribution=attribution)

        archive = ArchiveStore(arc_root)
        try:
            snap = admit_raster_source(
                source, dataset_id=dataset_id, archive=archive,
                opener=opener, resolver=resolver, allow_http=allow_http,
                max_bytes=cap)
        except UrlSafetyError as exc:
            raise RasterError(f"raster source URL denied: {exc}") from exc

        gpath = snap["path"]
        # inspect the archived ORIGINAL first (bounds/metadata), then convert
        meta = build_metadata(
            gpath, acquired_at=acquired_at, source=source_meta,
            processing_params=processing_params, extra=extra_meta)
        prior_locator = (source_meta or {}).get("original_locator")
        meta["source"] = {
            **(source_meta or {}),
            "original_locator": prior_locator or snap["original_source"],
            "source_snapshot": {
                "sha256": snap["sha256"],
                "size_bytes": snap["size_bytes"],
                "final_url": snap["final_url"],
                "archive_path": snap["path"],
            },
        }

        with tempfile.TemporaryDirectory(prefix="meridian-raster-") as td:
            # Conversion writes into td; require enough free space for one
            # full-size local copy when the archived size is known.
            size = snap.get("size_bytes") or 0
            if size:
                _require_temp_space(td, size)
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
                # Remotes are already archived locally by admit_raster_source.
                in_path = gpath if not gpath.startswith(("/vsicurl/", "/vsi")) \
                    else _download_bounded(gpath, td)
            if in_path.startswith("/vsicurl/") or in_path.startswith("/vsi"):
                raise RasterError("cannot publish remote source — "
                                  "admit_raster_source must archive first")
            # Stream hash + publish; O(chunk) RAM regardless of COG size.
            ref = store.put_file(
                "raster", in_path, ext="tif",
                content_type=COG_CONTENT_TYPE)
        return self._register_asset(
            asset_key=asset_key, dataset_id=dataset_id, version=version,
            locator=str(ref), sha256=ref.sha256, size_bytes=ref.size_bytes,
            metadata=meta, licence_domains=rights["licence_domains"],
            attribution=rights["attribution"])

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
            raise RasterError("tile_size must be an integer") from None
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
        q = ("SELECT asset_id FROM raster_assets"  # nosec B608  # noqa: S608 — status clause is a literal; value bound via %s
             + (" WHERE status=%s" if status else "")
             + " ORDER BY created_at DESC")
        rows = self.conn.execute(
            q, (status,) if status else ()).fetchall()
        return [self._asset_row(str(r[0])) for r in rows]

    def list_tilesets(self, status: str | None = None) -> list[dict]:
        q = ("SELECT t.tileset_key, t.generation, t.asset_id, t.config,"  # nosec B608  # noqa: S608 — status clause is a literal; value bound via %s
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


def _remote_size(gpath: str) -> int:
    """Return a definitive byte size or raise (fail closed).

    Ingest no longer uses this for remotes (archive/download enforces the
    cap while streaming). Kept for callers that still size a local path;
    unknown size is never treated as 'proceed'.
    """
    if gpath.startswith("/vsicurl/") or gpath.startswith("/vsi"):
        raise RasterError(
            "cannot size unvalidated remote /vsi path — archive the "
            "source through admit_raster_source first")
    try:
        return Path(gpath).stat().st_size
    except OSError as exc:
        raise RasterError(f"cannot determine source size: {exc}") from exc


def _is_probably_cog(path: str) -> bool:
    """True when the source already looks COG-structured (tiled +
    overviews) so conversion can be skipped. Remote /vsi paths are never
    treated as COG (ingest archives to a local blob first)."""
    if path.startswith("/vsicurl/") or path.startswith("/vsi"):
        return False
    try:
        rep = rcog.validate_cog(path)
        return rep["ok"]
    except Exception:
        return False


def _require_temp_space(path: str, needed_bytes: int) -> None:
    """Fail closed when the temp volume cannot hold ``needed_bytes``."""
    if needed_bytes <= 0:
        return
    free = shutil.disk_usage(path).free
    if free < needed_bytes:
        raise RasterError(
            f"insufficient temp space: need {needed_bytes} bytes, "
            f"have {free} free under {path}")


def _download_bounded(gpath: str, td: str) -> str:
    """Copy a raster to a local temp file by block windows.

    Kept for defensive materialization of any residual /vsi path and for
    bounded-memory tests. Normal ingest archives remotes via
    ``admit_raster_source`` first (issue #29), so this is rarely on the
    hot path. Peak RAM is O(block × bands), not O(raster).
    """
    import rasterio
    from rasterio.windows import Window

    out = str(Path(td) / "download.tif")
    with rasterio.open(gpath) as src:
        block_x = _DOWNLOAD_BLOCK
        block_y = _DOWNLOAD_BLOCK
        try:
            bx, by = src.block_shapes[0]
            if bx and by and bx <= 4096 and by <= 4096:
                block_x, block_y = int(bx), int(by)
        except Exception:  # noqa: S110 — block-shape probe; defaults are fine
            pass
        profile = src.profile.copy()
        profile.update(driver="GTiff", tiled=True,
                       blockxsize=block_x, blockysize=block_y,
                       compress="deflate")
        with rasterio.open(out, "w", **profile) as dst:
            for row in range(0, src.height, block_y):
                for col in range(0, src.width, block_x):
                    h = min(block_y, src.height - row)
                    w = min(block_x, src.width - col)
                    win = Window(col, row, w, h)
                    data = src.read(window=win)
                    dst.write(data, window=win)
            dst.update_tags(**src.tags())
            for i in range(1, src.count + 1):
                dst.update_tags(i, **src.tags(i))
                desc = src.descriptions[i - 1]
                if desc:
                    dst.set_band_description(i, desc)
    return out
