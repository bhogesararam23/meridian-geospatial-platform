"""Normalised-difference spectral indices from multi-band COG sources
(GEO-0011 M9-I).

NDVI = (NIR - Red) / (NIR + Red)      vegetation
NDWI = (Green - NIR) / (Green + NIR)  open water (McFeeters 1996)

Inputs are separate single-band rasters on the SAME 10 m grid (Sentinel-2 L2A
COGs: one file per band). Digital numbers are converted to surface
reflectance with the per-band ``scale`` / ``offset`` taken from the source's
own metadata (STAC ``raster:bands``) — never assumed — because Sentinel-2
processing baseline >= 04.00 adds a -1000 DN offset, and ignoring it biases
every index. A pixel is NODATA when any input band is nodata, when
either reflectance is negative (a DN below the offset — noise or deep shadow;
with both terms >= 0 the ratio is mathematically within [-1, 1]; without this,
a = 0.15 and b = -0.0999 gives NDVI = 5.0, which a real Sentinel-2 scene did
produce), when (a + b) <= 0, or (optionally) when the scene-classification
layer marks it unusable (cloud, shadow, snow, saturated). Nothing is clipped;
the count of pixels each mask removed is returned so it is visible, not
silent.

Declared metadata can be wrong. On a real Sentinel-2C scene (baseline 05.13)
STAC declared offset -0.1, but 85 % of red DNs were below 1000 and vegetation
red had a median DN of 421 — i.e. the pixels carry NO +1000 offset, and
applying the declared one turned 63 % of the scene negative. A usable pixel
whose reflectance is negative is physically meaningless, so when more than
``max_negative_fraction`` (default 10 %) of the usable pixels are negative the
call raises ``OffsetInconsistent`` instead of returning a plausible-looking
but wrong raster. An analyst who has verified the data can pass
``max_negative_fraction=1.0`` together with a corrected offset; the inputs
used are echoed in the result.

Processing is block-wise (O(block²) memory) over a lon/lat window, so a
regional extract reads only the bytes it needs from remote COGs.
"""
from __future__ import annotations

import numpy as np

NODATA = -9999.0


class OffsetInconsistent(ValueError):
    """Declared scale/offset contradicts the pixel statistics."""
# index -> (positive-term band, negative-term band): (a - b) / (a + b)
# nbr = Normalized Burn Ratio (NIR, SWIR) — same (a-b)/(a+b) family.
INDICES = {
    "ndvi": ("nir", "red"),
    "ndwi": ("green", "nir"),
    "nbr": ("nir", "swir"),
}
# Sentinel-2 SCL classes usable for land-surface indices:
# 4 vegetation, 5 not-vegetated, 6 water, 7 unclassified.
# Excluded: 0 nodata, 1 saturated/defective, 2 dark/topographic shadow,
# 3 cloud shadow, 8/9 cloud (medium/high), 10 thin cirrus, 11 snow/ice.
SCL_USABLE = (4, 5, 6, 7)


def to_reflectance(dn: np.ndarray, scale: float, offset: float,
                   nodata: float | None) -> tuple[np.ndarray, np.ndarray]:
    """(reflectance float32, valid mask). reflectance = dn*scale + offset."""
    valid = np.ones(dn.shape, bool) if nodata is None else (dn != nodata)
    return (dn.astype("float32") * np.float32(scale) + np.float32(offset)), valid


def normalised_difference(a: np.ndarray, b: np.ndarray,
                          valid: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(index float32 with NODATA, mask of pixels dropped for a negative
    reflectance or a+b <= 0). Surviving values are within [-1, 1]."""
    s = a + b
    ok = valid & (a >= 0) & (b >= 0) & (s > 0)
    nonpos = valid & ~ok
    out = np.full(a.shape, NODATA, "float32")
    out[ok] = (a[ok] - b[ok]) / s[ok]
    return out, nonpos


def compute_index_cog(index: str, bands: dict[str, dict], bounds: dict,
                      dst_path: str, *, scl: dict | None = None,
                      scl_usable: tuple = SCL_USABLE, block: int = 1024,
                      max_negative_fraction: float = 0.10) -> dict:
    """Write `index` over lon/lat `bounds` to a Float32 GeoTIFF at dst_path.

    bands: {"red": {"path":…, "scale":…, "offset":…}, "nir": {...}, ...}
    scl:   optional {"path": …} classification layer (any resolution; nearest-
           neighbour resampled onto the band grid).
    Returns {width,height,bounds,crs,valid_fraction,masked,stats,...}.
    """
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import transform_bounds
    from rasterio.windows import Window, bounds as win_bounds

    if index not in INDICES:
        raise ValueError(f"index must be one of {sorted(INDICES)}")
    if block < 8:
        raise ValueError("block must be >= 8")
    pos, neg = INDICES[index]
    for need in (pos, neg):
        if need not in bands:
            raise ValueError(f"{index} needs band {need!r}")
    ds_pos = rasterio.open(bands[pos]["path"])
    ds_neg = rasterio.open(bands[neg]["path"])
    ds_scl = rasterio.open(scl["path"]) if scl else None
    try:
        if ds_pos.crs is None or ds_pos.crs != ds_neg.crs \
                or ds_pos.transform != ds_neg.transform \
                or ds_pos.shape != ds_neg.shape:
            raise ValueError(f"{pos} and {neg} are not on the same grid")
        if ds_scl is not None and ds_scl.crs != ds_pos.crs:
            # ds_scl.window() interprets bounds in the SCL dataset's own CRS;
            # a mismatched CRS would silently sample the wrong geography
            # (review #195 / I2-1). Resolution may differ (nearest resample),
            # the CRS may not.
            raise ValueError(
                f"SCL layer CRS {ds_scl.crs} does not match band CRS "
                f"{ds_pos.crs}; reproject the classification layer first")
        w, s, e, n = (float(bounds[k]) for k in ("west", "south", "east", "north"))
        if not (w < e and s < n):
            raise ValueError("empty bounds")
        left, b, r, t = transform_bounds("EPSG:4326", ds_pos.crs, w, s, e, n)
        full = ds_pos.window(left, b, r, t).round_offsets().round_lengths()
        try:
            full = full.intersection(Window(0, 0, ds_pos.width, ds_pos.height))
        except rasterio.errors.WindowError:
            raise ValueError("bounds do not intersect the source raster") from None
        if full.width < 1 or full.height < 1:
            raise ValueError("bounds do not intersect the source raster")
        H, W = int(full.height), int(full.width)
        prof = {"driver": "GTiff", "dtype": "float32", "count": 1, "nodata": NODATA,
                "width": W, "height": H, "crs": ds_pos.crs,
                "transform": ds_pos.window_transform(full), "compress": "deflate",
                "tiled": True, "blockxsize": 256, "blockysize": 256, "predictor": 3}
        tot = valid_n = nonpos_n = scl_n = cand_n = 0
        s1 = s2 = 0.0
        vmin, vmax = np.inf, -np.inf
        hist = np.zeros(40, np.int64)               # [-1, 1] in 0.05 steps
        with rasterio.open(dst_path, "w", **prof) as dst:
            for y0 in range(0, H, block):
                for x0 in range(0, W, block):
                    h, wd = min(block, H - y0), min(block, W - x0)
                    win = Window(full.col_off + x0, full.row_off + y0, wd, h)
                    a_dn = ds_pos.read(1, window=win)
                    b_dn = ds_neg.read(1, window=win)
                    a, va = to_reflectance(a_dn, bands[pos]["scale"], bands[pos]["offset"],
                                           bands[pos].get("nodata"))
                    bb, vb = to_reflectance(b_dn, bands[neg]["scale"], bands[neg]["offset"],
                                            bands[neg].get("nodata"))
                    valid = va & vb
                    if ds_scl is not None:
                        sw = ds_scl.window(*win_bounds(win, ds_pos.transform))
                        c = ds_scl.read(1, window=sw, out_shape=(h, wd),
                                        resampling=Resampling.nearest, boundless=True,
                                        fill_value=0)
                        usable = np.isin(c, scl_usable)
                        scl_n += int((valid & ~usable).sum())
                        valid &= usable
                    cand_n += int(valid.sum())
                    out, nonpos = normalised_difference(a, bb, valid)
                    dst.write(out, 1, window=Window(x0, y0, wd, h))
                    ok = out != NODATA
                    tot += ok.size
                    valid_n += int(ok.sum())
                    nonpos_n += int(nonpos.sum())
                    if ok.any():
                        v = out[ok].astype("float64")
                        s1 += float(v.sum())
                        s2 += float((v * v).sum())
                        vmin, vmax = min(vmin, float(v.min())), max(vmax, float(v.max()))
                        hist += np.histogram(v, bins=40, range=(-1, 1))[0]
        neg_frac = (nonpos_n / cand_n) if cand_n else 0.0
        if neg_frac > max_negative_fraction:
            import os
            os.unlink(dst_path)
            raise OffsetInconsistent(
                f"{neg_frac:.1%} of usable pixels have negative reflectance or a "
                f"zero sum after applying the declared scale/offset "
                f"({ {k: (v['scale'], v['offset']) for k, v in bands.items() if k in (pos, neg)} }); "
                "the declared offset contradicts the pixel values")
    finally:
        ds_pos.close()
        ds_neg.close()
        if ds_scl is not None:
            ds_scl.close()
    mean = s1 / valid_n if valid_n else None
    std = (max(0.0, s2 / valid_n - mean * mean) ** 0.5) if valid_n else None
    return {"index": index, "width": W, "height": H, "crs": str(prof["crs"]),
            "pixels": tot, "valid_pixels": valid_n, "negative_fraction_of_usable": neg_frac,
            "valid_fraction": valid_n / tot if tot else 0.0,
            "masked": {"scl_unusable": scl_n, "negative_reflectance_or_zero_sum": nonpos_n,
                       "nodata_or_other": tot - valid_n - scl_n - nonpos_n},
            "stats": {"min": None if not valid_n else vmin,
                      "max": None if not valid_n else vmax,
                      "mean": mean, "std": std},
            "histogram": {"range": [-1, 1], "bins": 40, "counts": hist.tolist()},
            "inputs": {k: {kk: vv for kk, vv in v.items()} for k, v in bands.items()},
            "scl_usable": list(scl_usable) if scl else None}
