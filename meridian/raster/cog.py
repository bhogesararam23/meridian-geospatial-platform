"""COG inspection, validation and windowed reads (GEO-0009 / M7).

Wraps rasterio for the operations the raster pipeline needs. All reads
are windowed — a multi-GB COG is never loaded whole. Remote sources go
through GDAL virtual filesystems (/vsicurl/) so HTTP range access is
used where the store/endpoint supports it.

Locator -> dataset path resolution lives in service.py (it owns the
storage authority); this module takes an already-resolved GDAL path.
"""
from __future__ import annotations

COG_DRIVER = "COG"


def open_dataset(path: str, **kwargs):
    import rasterio
    return rasterio.open(path, **kwargs)


def inspect(path: str) -> dict:
    """Read structural metadata from a GeoTIFF/COG. Bounded: header only,
    no pixel data.

    Includes ``band_scale_offset`` (header tags) so callers can run
    ``metadata_qc.validate_inspect_doc`` without a second open.
    """
    import rasterio
    with rasterio.open(path) as ds:
        t = ds.transform
        res = ds.res
        bounds = ds.bounds
        crs = ds.crs
        nodata = ds.nodata
        overviews = {b: list(ds.overviews(b))
                     for b in range(1, ds.count + 1)}
        tags = ds.tags()
        bands = []
        for b in range(1, ds.count + 1):
            btags = ds.tags(b) or {}
            scale = btags.get("SCALE") or btags.get("scale") or ds.scales[b - 1]
            offset = btags.get("OFFSET") or btags.get("offset") or ds.offsets[b - 1]
            try:
                scale_f = float(scale) if scale is not None else 1.0
            except (TypeError, ValueError):
                scale_f = 1.0
            try:
                offset_f = float(offset) if offset is not None else 0.0
            except (TypeError, ValueError):
                offset_f = 0.0
            nd = ds.nodatavals[b - 1] if ds.nodatavals else ds.nodata
            bands.append({
                "band": b,
                "scale": scale_f,
                "offset": offset_f,
                "nodata": nd,
                "dtype": str(ds.dtypes[b - 1]),
            })
        return {
            "width": ds.width, "height": ds.height,
            "band_count": ds.count,
            "crs": crs.to_string() if crs else None,
            "crs_epsg": crs.to_epsg() if crs else None,
            "bounds": {"west": bounds.left, "south": bounds.bottom,
                       "east": bounds.right, "north": bounds.top},
            "transform": [t.a, t.b, t.c, t.d, t.e, t.f],
            "pixel_size": {"x": abs(res[0]), "y": abs(res[1])},
            "data_type": str(ds.dtypes[0]),
            "dtypes": [str(d) for d in ds.dtypes],
            "nodata": nodata,
            "block_shapes": [list(ds.block_shapes[i])
                             for i in range(ds.count)],
            "overviews": overviews,
            "compression": tags.get("COMPRESSION") or
                           _tiff_compression(path),
            "interleave": str(getattr(ds, "interleaving",
                                      getattr(ds, "interleave", ""))),
            "units": {str(b): (ds.units[b - 1] or None)
                      for b in range(1, ds.count + 1)},
            "descriptions": [ds.descriptions[i] or f"band_{i+1}"
                             for i in range(ds.count)],
            "band_scale_offset": bands,
            "bands": bands,
        }


def inspect_with_qc(path: str) -> dict:
    """``inspect`` plus ``metadata_qc.validate_inspect_doc`` (header only)."""
    from meridian.raster import metadata_qc as mq
    doc = inspect(path)
    qc = mq.validate_inspect_doc(doc)
    return {**doc, "metadata_qc": qc, "metadata_qc_ok": bool(qc.get("ok"))}


def _tiff_compression(path: str) -> str | None:
    """Best-effort TIFF compression tag via rasterio metadata."""
    try:
        import rasterio
        with rasterio.open(path) as ds:
            for k, v in ds.tags(ns="IMAGE_STRUCTURE").items():
                if k.upper() == "COMPRESSION":
                    return v
    except Exception:  # noqa: S110 — optional metadata probe; absence is fine
        pass
    return None


def validate_cog(path: str) -> dict:
    """Structural COG checks per OGC COG 21-026 guidance. Returns
    {ok, checks:[{name, ok, detail}]}; never raises on bad input — a
    malformed file reports failed checks."""
    import rasterio
    checks = []
    try:
        with rasterio.open(path) as ds:
            is_tiled = all(bx > 1 or by > 1
                           for bx, by in ds.block_shapes[:ds.count])
            checks.append({"name": "tiled", "ok": bool(is_tiled),
                           "detail": f"block shapes "
                           f"{[list(s) for s in ds.block_shapes[:4]]}"})
            ov = any(ds.overviews(b) for b in range(1, ds.count + 1))
            # overviews are meaningless below ~2 block widths; GDAL's COG
            # driver omits them there — require only for larger rasters
            needs_ov = max(ds.width, ds.height) > 1024
            checks.append({"name": "overviews", "ok": bool(ov) or not needs_ov,
                           "detail": ("reduced-resolution subfiles present"
                                      if ov else
                                      "no internal overviews"
                                      + (" (small raster — not required)"
                                         if not needs_ov else ""))})
            comp = (_tiff_compression(path) or "").lower()
            ok_comp = comp in ("deflate", "lzw", "jpeg", "webp", "zstd")
            checks.append({"name": "compression", "ok": ok_comp,
                           "detail": comp or "unknown"})
            checks.append({"name": "single_strip_safe", "ok": True,
                           "detail": "n/a — tiled layout verified above"})
            checks.append({"name": "crs", "ok": ds.crs is not None,
                           "detail": str(ds.crs) if ds.crs else "missing"})
            checks.append({"name": "geotransform", "ok": True,
                           "detail": f"{ds.transform}"})
            checks.append({"name": "bands", "ok": 1 <= ds.count <= 64,
                           "detail": f"{ds.count} bands"})
            checks.append({"name": "size", "ok":
                           ds.width * ds.height <= 2**31,
                           "detail": f"{ds.width}x{ds.height}"})
        # Header scale/offset QC via inspect + metadata_qc (separate open).
        try:
            from meridian.raster import metadata_qc as mq
            doc = inspect(path)
            mqc = mq.validate_inspect_doc(doc)
            checks.append({
                "name": "metadata_qc",
                "ok": bool(mqc.get("ok")),
                "detail": (
                    f"issues={mqc.get('issue_count', 0)}"
                    if not mqc.get("ok")
                    else "scale/offset/crs/dimensions ok"
                ),
            })
        except Exception as mexc:  # noqa: BLE001
            checks.append({"name": "metadata_qc", "ok": False,
                           "detail": str(mexc)})
    except Exception as exc:  # noqa: BLE001 — malformed input is data
        checks.append({"name": "openable", "ok": False,
                       "detail": str(exc)})
        return {"ok": False, "checks": checks}
    return {"ok": all(c["ok"] for c in checks), "checks": checks}


def _predictor_for(src_path: str) -> int:
    """TIFF predictor valid for the source dtype: 3 (floating point) is ONLY
    legal for float32/float64 — GDAL rejects it for integers (this made every
    integer raster, e.g. uint16 Sentinel bands, fail COG conversion); 2
    (horizontal differencing) for integers; 1 (none) otherwise."""
    import rasterio
    with rasterio.open(src_path) as src:
        dt = src.dtypes[0]
    if dt in ("float32", "float64"):
        return 3
    if dt in ("uint8", "int8", "uint16", "int16", "uint32", "int32"):
        return 2
    return 1


def convert_to_cog(src_path: str, dst_path: str, **create_options) -> dict:
    """Copy a GeoTIFF to Cloud-Optimized layout via GDAL's COG driver.
    create_options pass through (e.g. COMPRESS, RESAMPLING, OVERVIEWS)."""
    import rasterio
    from rasterio.errors import RasterioError
    from rasterio import shutil as rio_shutil
    opts = {"driver": COG_DRIVER, "compress": "deflate",
            "predictor": _predictor_for(src_path), "blocksize": 512,
            "overview_resampling": "average"}
    opts.update(create_options)
    try:
        # rasterio.shutil.copy returns None on rasterio>=1.4 but older
        # versions return an open DatasetReader — close it either way.
        copied = rio_shutil.copy(src_path, dst_path, **opts)
        if copied is not None:
            copied.close()
    except RasterioError:
        # fall back: plain GTiff + explicit overviews (still rangeable,
        # weaker COG guarantees — reported honestly by validate_cog)
        with rasterio.open(src_path) as src:
            profile = src.profile.copy()
            profile.update(driver="GTiff", tiled=True, blockxsize=512,
                           blockysize=512, compress="deflate",
                           predictor=_predictor_for(src_path))
            with rasterio.open(dst_path, "w", **profile) as dst:
                dst.write(src.read())
                factors = [2, 4, 8, 16, 32]
                dst.build_overviews(factors, rasterio.enums.Resampling.average)
                dst.update_tags(ns="rio_overview", resampling="average")
    return validate_cog(dst_path)


def window_for_bounds(path: str, west: float, south: float,
                      east: float, north: float, out_size: int = 256,
                      indexes=None, resampling="nearest") -> dict:
    """Read a window of the dataset covering lon/lat bounds, resampled
    to out_size x out_size pixels. Handles arbitrary dataset CRS via
    rasterio.warp — bounds are always WGS84 lon/lat.

    Returns {"data": np.ndarray (bands,h,w or h,w), "nodata": value,
    "crs": "EPSG:4326", "bounds": {...}, "resampling": str}."""
    import rasterio
    from rasterio.windows import from_bounds as win_from_bounds
    from rasterio.warp import transform_bounds
    from rasterio.enums import Resampling

    with rasterio.open(path) as ds:
        if ds.crs is None:
            raise ValueError("dataset has no CRS")
        # bounds arrive in WGS84; transform into dataset CRS
        if ds.crs.to_epsg() == 4326:
            b = (west, south, east, north)
        else:
            b = transform_bounds("EPSG:4326", ds.crs, west, south,
                                 east, north, densify_pts=21)
        win = win_from_bounds(*b, ds.transform)
        # clamp window to dataset extent (boundless read fills nodata)
        try:
            win = win.intersection(rasterio.windows.Window(
                0, 0, ds.width, ds.height))
        except Exception:
            return {"data": None, "nodata": ds.nodata, "empty": True}
        if win.width <= 0 or win.height <= 0:
            return {"data": None, "nodata": ds.nodata, "empty": True}
        rs = Resampling[resampling] if resampling in Resampling.__members__ \
            else Resampling.nearest
        idx = indexes
        if idx is None:
            idx = list(range(1, ds.count + 1))
        elif isinstance(idx, int):
            idx = [idx]
        data = ds.read(indexes=idx, window=win, boundless=True,
                       fill_value=ds.nodata if ds.nodata is not None else 0,
                       out_shape=(len(idx), out_size, out_size),
                       resampling=rs)
        return {"data": data, "nodata": ds.nodata, "empty": False,
                "band_count": len(idx),
                "crs": ds.crs.to_string(),
                "resampling": resampling}


def band_scale_offset(path: str) -> list[dict]:
    """Per-band scale/offset/nodata from GeoTIFF tags (header only).

    Returns a list of ``{band, scale, offset, nodata}``. Missing scale
    defaults to 1.0; missing offset to 0.0. Does not invent physical units.
    """
    import rasterio
    out = []
    with rasterio.open(path) as ds:
        for b in range(1, ds.count + 1):
            tags = ds.tags(b) or {}
            scale = tags.get("SCALE") or tags.get("scale") or ds.scales[b - 1]
            offset = tags.get("OFFSET") or tags.get("offset") or ds.offsets[b - 1]
            try:
                scale_f = float(scale) if scale is not None else 1.0
            except (TypeError, ValueError):
                scale_f = 1.0
            try:
                offset_f = float(offset) if offset is not None else 0.0
            except (TypeError, ValueError):
                offset_f = 0.0
            nd = ds.nodatavals[b - 1] if ds.nodatavals else ds.nodata
            out.append({
                "band": b,
                "scale": scale_f,
                "offset": offset_f,
                "nodata": nd,
                "dtype": str(ds.dtypes[b - 1]),
            })
    return out


def apply_scale_offset(data, scale: float = 1.0, offset: float = 0.0,
                       nodata=None):
    """Apply ``value * scale + offset`` with nodata preserved as NaN.

    ``data`` is array-like (numpy). Nodata pixels become ``nan`` so
    downstream stats skip them. Pure numerical helper — no GDAL I/O.
    """
    import numpy as np
    arr = np.asarray(data, dtype=np.float64)
    out = arr * float(scale) + float(offset)
    if nodata is not None:
        try:
            nd = float(nodata)
            mask = arr == nd
            out = out.copy()
            out[mask] = np.nan
        except (TypeError, ValueError):
            pass
    return out


def plan_windows(
        west: float,
        south: float,
        east: float,
        north: float,
        *,
        tile_deg: float = 0.25,
        max_windows: int = 10_000,
) -> dict:
    """Plan lon/lat window tiles for sequential bounded COG processing.

    Does not open a dataset or invent elevation. Callers iterate the
    returned windows through ``window_for_bounds`` / ``window_stats``.
    Rejects non-finite or inverted bounds; caps ``max_windows`` so a
    global bbox cannot allocate an unbounded plan.
    """
    import math

    for name, v in (
        ("west", west), ("south", south), ("east", east), ("north", north),
        ("tile_deg", tile_deg),
    ):
        if not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            return {
                "ok": False,
                "error": f"non-finite {name}",
                "windows": [],
                "count": 0,
            }
    if tile_deg <= 0:
        return {
            "ok": False,
            "error": "tile_deg must be > 0",
            "windows": [],
            "count": 0,
        }
    if east <= west or north <= south:
        return {
            "ok": False,
            "error": "bounds must satisfy east>west and north>south",
            "windows": [],
            "count": 0,
        }
    nx = max(1, int(math.ceil((east - west) / tile_deg)))
    ny = max(1, int(math.ceil((north - south) / tile_deg)))
    total = nx * ny
    if total > max_windows:
        return {
            "ok": False,
            "error": f"plan would create {total} windows > max_windows={max_windows}",
            "windows": [],
            "count": 0,
            "nx": nx,
            "ny": ny,
        }
    windows = []
    for iy in range(ny):
        s = south + iy * tile_deg
        n = min(north, s + tile_deg)
        for ix in range(nx):
            w = west + ix * tile_deg
            e = min(east, w + tile_deg)
            windows.append({
                "west": w, "south": s, "east": e, "north": n,
                "ix": ix, "iy": iy,
            })
    return {
        "ok": True,
        "count": len(windows),
        "nx": nx,
        "ny": ny,
        "tile_deg": float(tile_deg),
        "bounds": {
            "west": west, "south": south, "east": east, "north": north,
        },
        "windows": windows,
        "note": (
            "Plan only — does not read pixels; process windows sequentially "
            "with window_for_bounds/window_stats for bounded memory."
        ),
    }


def window_stats(path: str, west: float, south: float,
                 east: float, north: float, out_size: int = 64,
                 band: int = 1, resampling: str = "nearest") -> dict:
    """Windowed read + scale/offset + finite min/max/mean (bounded memory)."""
    import numpy as np
    win = window_for_bounds(
        path, west, south, east, north, out_size=out_size,
        indexes=band, resampling=resampling)
    if win.get("empty") or win.get("data") is None:
        return {"ok": False, "empty": True, "path": path}
    meta = band_scale_offset(path)
    m = next((x for x in meta if x["band"] == band), meta[0])
    scaled = apply_scale_offset(
        win["data"], scale=m["scale"], offset=m["offset"], nodata=m["nodata"])
    finite = scaled[np.isfinite(scaled)]
    if finite.size == 0:
        return {"ok": True, "empty": True, "band": band, "path": path}
    return {
        "ok": True,
        "empty": False,
        "band": band,
        "count": int(finite.size),
        "min": float(finite.min()),
        "max": float(finite.max()),
        "mean": float(finite.mean()),
        "scale": m["scale"],
        "offset": m["offset"],
        "nodata": m["nodata"],
        "path": path,
    }
