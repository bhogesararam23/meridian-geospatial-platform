"""Raster tile serving API (GEO-0009 / M7, Workstream G).

Serves rendered PNG/WebP/Terrarium tiles from registered COG assets.
Tiles are computed on demand via windowed rasterio reads against the
immutable object-store locator — never from client-supplied URLs.

Run:  uvicorn meridian.raster.server:app --port 8792
"""
from __future__ import annotations

import hashlib
import io
import math
import os
import threading

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from ..db import connect
from .service import RasterService, gdal_path_for_locator, RasterError

app = FastAPI(title="Meridian Raster Server", version="0.1.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"],
    allow_methods=["GET", "HEAD", "OPTIONS"],
    allow_headers=["Range", "If-None-Match"],
    expose_headers=["ETag", "Content-Length", "Cache-Control"],
)

MAX_TILE_PX = 1024
WEBMERC_MAX_LAT = 85.05112878

# Bound concurrent COG renders: each miss is CPU-heavy (windowed
# rasterio read + numpy/PIL encode), and the endpoint runs in FastAPI's
# threadpool. Without a bound, a cold-cache burst saturates all cores
# and every request blows the gateway's read timeout -> 503s. Excess
# requests queue here instead; the gateway allows raster tiles 120s
# (BIG_READ) so a modest queue still completes.
_RENDER_SLOTS = int(os.environ.get("MERIDIAN_RASTER_MAX_RENDERS", "4"))
_render_sem = threading.BoundedSemaphore(max(1, _RENDER_SLOTS))


def _svc() -> RasterService:
    return RasterService(connect(), actor="meridian/raster-api")


@app.get("/health")
def health():
    return {"ok": True, "service": "meridian-raster"}


@app.get("/v1/raster/assets")
def list_assets(status: str | None = None):
    conn = connect()
    try:
        return {"assets": RasterService(conn).list_assets(status)}
    finally:
        conn.close()


@app.get("/v1/raster/assets/{asset_id}")
def get_asset(asset_id: str):
    conn = connect()
    try:
        a = RasterService(conn).get_asset(asset_id)
        from .stac import asset_to_stac_item
        return {"asset": a, "stac_item": asset_to_stac_item(a)}
    except RasterError as exc:
        raise HTTPException(404, str(exc)) from exc
    finally:
        conn.close()


@app.get("/v1/raster/collections")
def list_collections():
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT dataset_id, count(*) FROM raster_assets"
            " WHERE status IN ('validated','published')"
            " GROUP BY dataset_id ORDER BY dataset_id").fetchall()
        return {"collections": [
            {"id": r[0], "item_count": r[1],
             "href": f"/v1/raster/collections/{r[0]}"} for r in rows]}
    finally:
        conn.close()


@app.get("/v1/raster/collections/{collection_id}/items")
def collection_items(collection_id: str):
    conn = connect()
    try:
        svc = RasterService(conn)
        assets = [a for a in svc.list_assets()
                  if (a["collection_id"] or a["dataset_id"])
                  == collection_id]
        from .stac import asset_to_stac_item
        return {"items": [asset_to_stac_item(a) for a in assets],
                "collection": collection_id}
    finally:
        conn.close()


@app.get("/v1/raster/cache")
def cache_stats():
    from .cache import get_cache
    return {"cache": get_cache().stats()}


@app.get("/v1/raster/tilesets")
def list_tilesets(status: str | None = None):
    conn = connect()
    try:
        return {"tilesets": RasterService(conn).list_tilesets(status)}
    finally:
        conn.close()


@app.get("/v1/raster/tilesets/{tileset_key}")
def get_tileset(tileset_key: str, generation: int | None = None):
    conn = connect()
    try:
        return {"tileset": RasterService(conn).get_tileset(
            tileset_key, generation)}
    except RasterError as exc:
        raise HTTPException(404, str(exc)) from exc
    finally:
        conn.close()


# ---------------- tile math ----------------

def _tile_lonlat_bounds(z: int, x: int, y: int):
    """Web-Mercator XYZ tile -> (west,south,east,north) lon/lat."""
    n = 2 ** z
    west = x / n * 360 - 180
    east = (x + 1) / n * 360 - 180
    def lat(ty):
        return math.degrees(math.atan(math.sinh(math.pi *
                           (1 - 2 * ty / n))))
    north = lat(y)
    south = lat(y + 1)
    return west, max(south, -WEBMERC_MAX_LAT), \
        east, min(north, WEBMERC_MAX_LAT)


def _overlaps_asset(meta: dict, west, south, east, north) -> bool:
    b = meta["bounds"]
    return not (east <= b["west"] or west >= b["east"] or
                north <= b["south"] or south >= b["north"])


# ---------------- tile rendering ----------------

def _render_tile(ts: dict, z: int, x: int, y: int, fmt: str) -> bytes:
    """Windowed COG read -> PNG/WebP/Terrarium bytes."""
    import numpy as np
    from . import cog as rcog
    meta = ts["metadata"]
    west, south, east, north = _tile_lonlat_bounds(z, x, y)
    if not _overlaps_asset(meta, west, south, east, north):
        raise HTTPException(404, "tile outside asset bounds")
    cfg = ts["config"] or {}
    size = int(cfg.get("tile_size", 256))
    if size > MAX_TILE_PX:
        raise HTTPException(400, "tile_size too large")
    bands = cfg.get("bands") or list(range(1, meta["band_count"] + 1))[:3]
    resampling = cfg.get("resampling", "nearest")
    gpath = gdal_path_for_locator(ts["cog_locator"])
    try:
        out = rcog.window_for_bounds(gpath, west, south, east, north,
                                     out_size=size, indexes=bands,
                                     resampling=resampling)
    except Exception as exc:
        raise HTTPException(422, f"raster read failed: {exc}") from exc
    if out.get("empty") or out["data"] is None:
        raise HTTPException(404, "no data in tile window")
    arr = np.asarray(out["data"], dtype=np.float64)
    nodata = out.get("nodata")
    img = _bands_to_image(arr, meta, cfg, nodata, fmt)
    if img is None:
        raise HTTPException(422, "unsupported band/format combination")
    buf = io.BytesIO()
    img.save(buf, format="PNG" if fmt != "webp" else "WEBP",
             optimize=True)
    return buf.getvalue()


def _bands_to_image(arr, meta, cfg, nodata, fmt):
    """numpy (bands,h,w) -> PIL image. Single band + terrarium ->
    elevation PNG; 1-3 bands -> RGB(A) PNG/WebP; colormap applied for
    single-band visual layers."""
    import numpy as np
    from PIL import Image
    bands = arr.shape[0] if arr.ndim == 3 else 1
    if fmt == "terrarium":
        if bands != 1:
            return None
        elev = arr[0] if arr.ndim == 3 else arr
        return _terrarium_png(elev, nodata)
    # visual path
    if arr.ndim == 2 or bands == 1:
        gray = arr[0] if arr.ndim == 3 else arr
        cmap = cfg.get("colormap")
        if cmap:
            rgb = _apply_colormap(gray, cmap, nodata)
            return Image.fromarray(rgb, "RGBA")
        # stretch to 8-bit
        valid = gray[np.isfinite(gray)]
        if nodata is not None:
            valid = valid[valid != nodata]
        if valid.size == 0:
            return None
        lo, hi = np_percentile(valid, 2), np_percentile(valid, 98)
        norm = np.clip((gray - lo) / max(hi - lo, 1e-9), 0, 1)
        u8 = (norm * 255).astype(np.uint8)
        alpha = np.full(gray.shape, 255, np.uint8)
        if nodata is not None:
            alpha[gray == nodata] = 0
            u8[gray == nodata] = 0
        rgba = np.dstack([u8, u8, u8, alpha])
        return Image.fromarray(rgba, "RGBA")
    # multiband -> RGB
    rgb = np.moveaxis(arr[:3], 0, -1)
    if rgb.dtype != np.uint8:
        rgb = _scale_bands(rgb, nodata)
    if rgb.shape[2] == 3:
        alpha = np.ones(rgb.shape[:2] + (1,), np.uint8) * 255
        if nodata is not None:
            alpha[(arr[0] == nodata)] = 0
        return Image.fromarray(np.concatenate([rgb, alpha], axis=2),
                               "RGBA")
    return Image.fromarray(rgb[:, :, :3], "RGB")


def np_percentile(a, q):
    import numpy as np
    return float(np.percentile(a, q)) if a.size else 0.0


def _scale_bands(rgb, nodata):
    import numpy as np
    out = np.zeros(rgb.shape, np.uint8)
    for i in range(rgb.shape[2]):
        b = rgb[:, :, i]
        valid = b[np.isfinite(b)]
        if nodata is not None:
            valid = valid[valid != nodata]
        if valid.size == 0:
            continue
        lo, hi = np.percentile(valid, 2), np.percentile(valid, 98)
        out[:, :, i] = (np.clip((b - lo) / max(hi - lo, 1e-9), 0, 1)
                        * 255).astype(np.uint8)
    return out


def _apply_colormap(gray, name, nodata):
    """Built-in ramps; returns RGBA uint8. Unknown names raise —
    registration validates against KNOWN_COLORMAPS, so reaching here
    with an unknown name means corrupt config (500-class), not a
    client typo."""
    import numpy as np
    from .model import FIXED_COLORMAP_RANGE, KNOWN_COLORMAPS
    ramps = {
        "terrain": [(48, 36, 24), (110, 90, 60), (140, 120, 80),
                    (90, 130, 70), (60, 110, 60), (220, 220, 210),
                    (240, 240, 240)],
        "gray": [(0, 0, 0), (255, 255, 255)],
        # NDVI: bare/water browns -> sparse yellow-green -> dense green
        "ndvi": [(120, 90, 60), (190, 170, 110), (235, 225, 150),
                 (170, 205, 90), (90, 165, 60), (30, 115, 45), (0, 70, 30)],
    }
    if name not in KNOWN_COLORMAPS:
        raise ValueError(f"unknown colormap {name!r}")
    stops = ramps[name]
    valid = gray[np.isfinite(gray)]
    if nodata is not None:
        valid = valid[valid != nodata]
    if name in FIXED_COLORMAP_RANGE:
        lo, hi = FIXED_COLORMAP_RANGE[name]
    else:
        lo = float(np.percentile(valid, 2)) if valid.size else 0
        hi = float(np.percentile(valid, 98)) if valid.size else 1
    t = np.clip((gray - lo) / max(hi - lo, 1e-9), 0, 1)
    pos = t * (len(stops) - 1)
    i0 = np.floor(pos).astype(int)
    i1 = np.minimum(i0 + 1, len(stops) - 1)
    f = (pos - i0)[..., None]
    c0 = np.array(stops, float)[i0]
    c1 = np.array(stops, float)[i1]
    rgb = (c0 * (1 - f) + c1 * f).astype(np.uint8)
    alpha = np.full(gray.shape, 255, np.uint8)
    if nodata is not None:
        alpha[gray == nodata] = 0
    return np.concatenate([rgb, alpha[..., None]], axis=2)


def _terrarium_png(elev, nodata):
    """Encode elevation (metres) as Terrarium PNG: h = R*256 + G + B/256
    - 32768, 8-bit RGB. Decoder lives in renderer/src/hillshade.js."""
    import numpy as np
    from PIL import Image
    e = np.asarray(elev, dtype=np.float64)
    enc = np.clip(e + 32768.0, 0, 65535.0)
    r = (enc / 256.0).astype(np.uint8)
    g = (enc % 256.0).astype(np.uint8)
    b = ((enc - np.floor(enc)) * 256.0).astype(np.uint8)
    alpha = np.full(e.shape, 255, np.uint8)
    if nodata is not None:
        m = e == nodata
        r[m] = g[m] = b[m] = 0
        alpha[m] = 0
    return Image.fromarray(np.dstack([r, g, b, alpha]), "RGBA")


@app.get("/v1/raster/tilesets/{tileset_key}/{z}/{x}/{y}.{fmt}")
def raster_tile(tileset_key: str, z: int, x: int, y: int, fmt: str,
                request: Request,
                generation: int | None = None):
    if fmt not in ("png", "webp", "terrarium"):
        raise HTTPException(404, "unsupported format")
    conn = connect()
    try:
        svc = RasterService(conn)
        ts = svc.get_tileset(tileset_key, generation)
        if ts["status"] != "active":
            raise HTTPException(409, f"tileset status={ts['status']}")
        if not (ts["min_zoom"] <= z <= ts["max_zoom"]):
            raise HTTPException(404, "zoom outside tileset range")
        n = 2 ** z
        if not (0 <= x < n and 0 <= y < n):
            raise HTTPException(400, "tile coords out of range")
        etag = '"' + hashlib.sha256(
            f"{tileset_key}/{ts['generation']}/{z}/{x}/{y}/{fmt}"
            .encode()).hexdigest()[:16] + '"'
        headers = {"Cache-Control": "public, max-age=300", "ETag": etag,
                   "X-Raster-Asset": ts["manifest"].get("asset_key", ""),
                   "X-Attribution": ts.get("attribution") or ""}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        from .cache import get_cache, render_key
        cache = get_cache()
        ckey = render_key(ts, z, x, y, fmt)
        try:
            with _render_sem:
                data = cache.get_or_render(
                    ckey, lambda: _render_tile(ts, z, x, y, fmt))
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(500, f"raster render failed: {exc}") from exc
        media = {"png": "image/png", "webp": "image/webp",
                 "terrarium": "image/png"}[fmt]
        return Response(data, media_type=media, headers=headers)
    except RasterError as exc:
        raise HTTPException(404, str(exc)) from exc
    finally:
        conn.close()
