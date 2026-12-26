"""Spatial subsetting for regional packages (GEO-0011 M9-K).

Vector: copy only the PMTiles tiles whose Web-Mercator footprint
intersects the region bounds (tile bytes are copied verbatim — still
gzip MVT, byte-identical to the source tile). Raster: windowed,
block-by-block copy of the region window of a COG into a new COG.

Both are bounded-memory: PMTiles via the writer's spooled tile data (only
directory entries stay in RAM); rasters one 256x256 block at a time.
"""
from __future__ import annotations

import gzip  # noqa: F401  (tiles stay compressed; kept for clarity)
import hashlib
import math
import mmap
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def open_pmtiles_bytes(fileobj) -> Iterator:
    """Yield a PMTiles get_bytes callable and always close the mmap.

    ``pmtiles.reader.MmapSource`` never closes its mapping. On Windows
    that leaves the file locked, so TemporaryDirectory cleanup fails
    with WinError 32 during deep `.mrregion` verification.
    """
    mapping = mmap.mmap(fileobj.fileno(), 0, access=mmap.ACCESS_READ)
    try:
        def get_bytes(offset, length):
            return mapping[offset:offset + length]
        yield get_bytes
    finally:
        mapping.close()

WEBMERC_MAX_LAT = 85.0511287798066


def norm_bounds(bounds) -> dict:
    if isinstance(bounds, dict):
        b = {k: float(bounds[k]) for k in ("west", "south", "east", "north")}
    else:
        w, s, e, n = (float(v) for v in bounds)
        b = {"west": w, "south": s, "east": e, "north": n}
    if not (-180 <= b["west"] < b["east"] <= 180
            and -90 <= b["south"] < b["north"] <= 90):
        raise ValueError(f"invalid bounds {b}")
    return b


def tile_bounds_deg(z: int, x: int, y: int) -> tuple:
    """(west, south, east, north) of a Web-Mercator XYZ tile."""
    n = 2 ** z
    west = x / n * 360.0 - 180.0
    east = (x + 1) / n * 360.0 - 180.0

    def lat(ty):
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * ty / n))))
    return (west, max(lat(y + 1), -WEBMERC_MAX_LAT),
            east, min(lat(y), WEBMERC_MAX_LAT))


def _intersects(tb: tuple, b: dict) -> bool:
    return not (tb[2] < b["west"] or tb[0] > b["east"]
                or tb[3] < b["south"] or tb[1] > b["north"])


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------- vector

def subset_pmtiles(src: str | Path, bounds, out: str | Path) -> dict:
    """Write a PMTiles archive holding only tiles that intersect
    `bounds`. Returns facts about the subset (tile counts per zoom,
    source/destination sha256). Web-Mercator archives only."""
    from pmtiles.reader import Reader, all_tiles
    from pmtiles.tile import zxy_to_tileid, Compression, TileType  # noqa
    from pmtiles.writer import Writer

    b = norm_bounds(bounds)
    src, out = Path(src), Path(out)
    src_sha = sha256_file(src)
    kept: dict[int, int] = {}
    total_src = 0
    with open(src, "rb") as f_in, open(out, "wb") as f_out:
        with open_pmtiles_bytes(f_in) as get_bytes:
            rd = Reader(get_bytes)
            header, meta = rd.header(), dict(rd.metadata())
            m = (meta.get("meridian") or {})
            if m.get("matrix") not in (None, "webmerc"):
                raise ValueError(
                    f"spatial subsetting supports webmerc archives only "
                    f"(matrix={m.get('matrix')!r})")
            w = Writer(f_out)
            for (z, x, y), data in all_tiles(get_bytes):
                total_src += 1
                if not _intersects(tile_bounds_deg(z, x, y), b):
                    continue
                w.write_tile(zxy_to_tileid(z, x, y), data)
                kept[z] = kept.get(z, 0) + 1
            if not kept:
                raise ValueError("no tiles intersect the region bounds")
        zs = sorted(kept)
        clip = {"west": max(b["west"], -180.0),
                "east": min(b["east"], 180.0),
                "south": max(b["south"], -WEBMERC_MAX_LAT),
                "north": min(b["north"], WEBMERC_MAX_LAT)}
        h = dict(header)
        h.update({
            "min_zoom": zs[0], "max_zoom": zs[-1], "center_zoom": zs[0],
            "min_lon_e7": int(clip["west"] * 1e7),
            "max_lon_e7": int(clip["east"] * 1e7),
            "min_lat_e7": int(clip["south"] * 1e7),
            "max_lat_e7": int(clip["north"] * 1e7),
            "center_lon_e7": int((clip["west"] + clip["east"]) / 2 * 1e7),
            "center_lat_e7": int((clip["south"] + clip["north"]) / 2 * 1e7),
        })
        mm = dict(m)
        mm.update({
            "tile_count": sum(kept.values()), "zooms": zs,
            "subset": {"bounds": b, "source_sha256": src_sha,
                       "source_tile_count": total_src},
        })
        meta["meridian"] = mm
        meta["name"] = f"{meta.get('name', 'meridian')}-subset"
        w.finalize(h, meta)
    return {"source_sha256": src_sha, "sha256": sha256_file(out),
            "size_bytes": out.stat().st_size,
            "source_tile_count": total_src,
            "tile_count": sum(kept.values()),
            "tiles_per_zoom": {str(z): n for z, n in sorted(kept.items())},
            "zooms": zs, "bounds": b}


# ------------------------------------------------------------- raster

def subset_cog(src: str | Path, bounds, out: str | Path,
               block: int = 256) -> dict:
    """Copy the region window of a raster into a new COG, one block at a
    time. Bounds are lon/lat and are transformed to the raster CRS."""
    import rasterio
    from rasterio.shutil import copy as rio_copy
    from rasterio.transform import Affine  # noqa: F401
    from rasterio.warp import transform_bounds
    from rasterio.windows import Window, from_bounds

    b = norm_bounds(bounds)
    src, out = Path(src), Path(out)
    src_sha = sha256_file(src)
    with rasterio.open(src) as ds:
        if ds.crs is None:
            raise ValueError("raster has no CRS")
        left, btm, r, t = transform_bounds("EPSG:4326", ds.crs, b["west"],
                                        b["south"], b["east"], b["north"],
                                        densify_pts=21)
        win = from_bounds(left, btm, r, t, transform=ds.transform)
        col0 = max(0, int(math.floor(win.col_off)))
        row0 = max(0, int(math.floor(win.row_off)))
        col1 = min(ds.width, int(math.ceil(win.col_off + win.width)))
        row1 = min(ds.height, int(math.ceil(win.row_off + win.height)))
        if col1 <= col0 or row1 <= row0:
            raise ValueError("region does not overlap the raster")
        w, h = col1 - col0, row1 - row0
        transform = ds.window_transform(Window(col0, row0, w, h))
        profile = ds.profile.copy()
        profile.update(driver="GTiff", width=w, height=h,
                       transform=transform, tiled=True,
                       blockxsize=block, blockysize=block,
                       compress="deflate", BIGTIFF="IF_SAFER")
        for k in ("photometric", "interleave"):
            profile.pop(k, None)
        fd, tmp_name = tempfile.mkstemp(suffix=".tif", dir=out.parent)
        os.close(fd)  # mkstemp returns (fd, path); an open fd locks the
        # file on Windows and would make tmp.unlink raise PermissionError
        tmp = Path(tmp_name)
        try:
            with rasterio.open(tmp, "w", **profile) as dst:
                for r0 in range(0, h, block):
                    for c0 in range(0, w, block):
                        ww = Window(c0, r0, min(block, w - c0),
                                    min(block, h - r0))
                        src_win = Window(col0 + c0, row0 + r0, ww.width,
                                         ww.height)
                        dst.write(ds.read(window=src_win), window=ww)
                dst.update_tags(**ds.tags())
                for i in range(1, ds.count + 1):
                    dst.update_tags(i, **ds.tags(i))
            # rasterio.shutil.copy returns None on rasterio>=1.4 but older
            # versions return an open DatasetReader — close it either way.
            copied = rio_copy(tmp, out, driver="COG", compress="DEFLATE",
                              BLOCKSIZE=block)
            if copied is not None:
                copied.close()
        finally:
            tmp.unlink(missing_ok=True)
        src_px = ds.width * ds.height
    with rasterio.open(out) as o:
        ob = transform_bounds(o.crs, "EPSG:4326", *o.bounds)
        facts = {"width": o.width, "height": o.height, "count": o.count,
                 "dtype": o.dtypes[0], "crs": str(o.crs),
                 "bounds": {"west": ob[0], "south": ob[1], "east": ob[2],
                            "north": ob[3]}}
    return {"source_sha256": src_sha, "sha256": sha256_file(out),
            "size_bytes": out.stat().st_size,
            "source_pixels": src_px, "pixels": facts["width"] * facts["height"],
            "window": {"col_off": col0, "row_off": row0, "width": w,
                       "height": h}, "raster": facts, "bounds": b}
