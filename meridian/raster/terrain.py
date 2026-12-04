"""Terrain derivatives from elevation rasters (GEO-0011 / M9 §11.2).

Hillshade, slope and aspect computed with Horn's 3x3 gradient method
on the source DEM. Processing is block-wise with a 1-pixel halo so
peak memory is bounded regardless of raster size; nodata propagates —
a pixel is nodata if it or any of its 8 neighbours is nodata (edge
effects are explicit, never silently interpolated).

Outputs are Float32 GeoTIFFs with nodata=-9999.0:
  hillshade  unitless 0..1  (azimuth deg clockwise from north,
                             altitude deg above horizon)
  slope      degrees 0..90
  aspect     degrees 0..360 clockwise from north (downslope dir.)

Units caveat: slope/aspect assume the vertical unit equals the
horizontal unit after CRS handling. For geographic (EPSG:4326) DEMs
we convert pixel size to metres via the local latitude before
differentiating — callers must not feed unprojected degree pixels
without this correction (handled internally).
"""
from __future__ import annotations

import math

import numpy as np

NODATA = -9999.0
_KINDS = ("hillshade", "slope", "aspect")


def _pixel_size_m(ds, row_center: float) -> tuple[float, float]:
    """Ground pixel size (x, y) in metres at row_center.
    Geographic CRS (EPSG:4326) -> metres via cos(lat); projected CRS
    -> metres directly from the affine transform."""
    t = ds.transform
    resx = math.hypot(t.a, t.b)
    resy = math.hypot(t.d, t.e)
    if ds.crs is not None and ds.crs.to_epsg() == 4326:
        # y = f + e*row gives latitude in degrees (e < 0 north-up)
        lat = t.f + t.e * row_center
        lat = max(-85.0, min(85.0, lat))
        m_per_deg = 111320.0 * math.cos(math.radians(lat))
        return resx * m_per_deg, resy * m_per_deg
    return resx, resy


def _horn_grads(e: np.ndarray, csx: float, csy: float,
                valid: np.ndarray):
    """Horn 3x3 gradients. e: float64 (h,w) with nodata filled 0;
    valid: bool mask of usable pixels. Returns (dzdx, dzdy, ok) where
    ok marks pixels whose full 3x3 neighbourhood is valid."""
    h, w = e.shape
    dzdx = np.full((h, w), np.nan)
    dzdy = np.full((h, w), np.nan)
    ok = np.zeros((h, w), bool)
    if h < 3 or w < 3:
        return dzdx, dzdy, ok
    # interior pixels only — edges get ok=False (nodata)
    z = e
    dzdx[1:-1, 1:-1] = (
        (z[0:-2, 2:] + 2 * z[1:-1, 2:] + z[2:, 2:])
        - (z[0:-2, 0:-2] + 2 * z[1:-1, 0:-2] + z[2:, 0:-2])
    ) / (8.0 * csx)
    dzdy[1:-1, 1:-1] = (
        (z[2:, 0:-2] + 2 * z[2:, 1:-1] + z[2:, 2:])
        - (z[0:-2, 0:-2] + 2 * z[0:-2, 1:-1] + z[0:-2, 2:])
    ) / (8.0 * csy)
    # neighbourhood validity: exact Chebyshev-1 dilation of the
    # invalid mask — a pixel is unusable if any of its 8 neighbours
    # (or itself) is nodata, because Horn's 3x3 window touches all 9.
    inv = ~valid
    h = inv.copy()
    h[:, 1:] |= inv[:, :-1]
    h[:, :-1] |= inv[:, 1:]
    v = h.copy()
    v[1:, :] |= h[:-1, :]
    v[:-1, :] |= h[1:, :]
    ok = valid & ~(inv | h | v)
    ok[0, :] = ok[-1, :] = ok[:, 0] = ok[:, -1] = False
    return dzdx, dzdy, ok


def compute_block(elev: np.ndarray, nodata, csx: float, csy: float,
                  kind: str, azimuth: float = 315.0,
                  altitude: float = 45.0) -> np.ndarray:
    """Pure numpy derivative on one (padded) block. elev may contain
    nodata; returns float32 (h,w) with NODATA fill."""
    e = np.asarray(elev, dtype=np.float64)
    if nodata is None:
        valid = np.isfinite(e)
        fill = np.nan_to_num(e, nan=0.0, posinf=0.0, neginf=0.0)
    else:
        valid = e != nodata
        valid &= np.isfinite(e)
        fill = np.where(valid, e, 0.0)
    dzdx, dzdy, ok = _horn_grads(fill, csx, csy, valid)
    out = np.full(e.shape, NODATA, np.float32)
    if kind == "slope":
        slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
        out[ok] = slope[ok].astype(np.float32)
    elif kind == "aspect":
        # downslope direction, clockwise from north.
        # dzdx = d/d(east); dzdy rows increase southward, so the
        # north component of the downslope vector is +dzdy and the
        # east component is -dzdx: aspect = atan2(east, north)
        aspect = (np.degrees(np.arctan2(-dzdx, dzdy)) + 360.0) % 360.0
        out[ok] = aspect[ok].astype(np.float32)
    elif kind == "hillshade":
        slope = np.arctan(np.hypot(dzdx, dzdy))
        aspect = np.arctan2(-dzdx, dzdy)
        alt = math.radians(altitude)
        az = math.radians(azimuth)
        hs = (math.sin(alt) * np.cos(slope)
              + math.cos(alt) * np.sin(slope)
              * np.cos(az - aspect))
        out[ok] = np.clip(hs[ok], 0.0, 1.0).astype(np.float32)
    else:
        raise ValueError(f"unknown terrain kind {kind!r}")
    return out


def terrain_derivative(src_path: str, dst_path: str, kind: str, *,
                       azimuth: float = 315.0, altitude: float = 45.0,
                       block: int = 256) -> dict:
    """Compute a terrain derivative of a single-band elevation raster
    and write a Float32 GeoTIFF at dst_path.

    Block-wise with 1px halo: memory is O(block²) regardless of source
    size. Requires a single-band source with a defined CRS; nodata is
    honoured. Returns cog.inspect(dst_path)."""
    import rasterio
    from rasterio.windows import Window
    from . import cog as rcog

    if kind not in _KINDS:
        raise ValueError(f"kind must be one of {_KINDS}")
    if block < 8:
        raise ValueError("block must be >= 8")
    with rasterio.open(src_path) as ds:
        if ds.count != 1:
            raise ValueError(
                f"terrain derivatives require a single-band DEM, "
                f"got {ds.count} bands")
        if ds.crs is None:
            raise ValueError("source raster has no CRS")
        nodata = ds.nodata
        profile = ds.profile.copy()
        profile.update(dtype="float32", count=1, nodata=NODATA,
                       compress="deflate", tiled=True,
                       blockxsize=256, blockysize=256)
        H, W = ds.height, ds.width
        # process in blocks with 1px halo on each side
        with rasterio.open(dst_path, "w", **profile) as dst:
            for y0 in range(0, H, block):
                for x0 in range(0, W, block):
                    wy0, wx0 = max(0, y0 - 1), max(0, x0 - 1)
                    wy1 = min(H, y0 + block + 1)
                    wx1 = min(W, x0 + block + 1)
                    win = Window(wx0, wy0, wx1 - wx0, wy1 - wy0)
                    arr = ds.read(1, window=win, boundless=True,
                                  fill_value=nodata
                                  if nodata is not None else 0)
                    csx, csy = _pixel_size_m(ds, y0 + block / 2)
                    out = compute_block(arr, nodata, csx, csy, kind,
                                        azimuth=azimuth,
                                        altitude=altitude)
                    # interior of the padded block maps back to the
                    # output block; clip halo that fell outside source
                    iy0 = y0 - wy0
                    ix0 = x0 - wx0
                    ih = min(block, H - y0)
                    iw = min(block, W - x0)
                    dst.write(out[iy0:iy0 + ih, ix0:ix0 + iw], 1,
                              window=Window(x0, y0, iw, ih))
    return rcog.inspect(dst_path)
