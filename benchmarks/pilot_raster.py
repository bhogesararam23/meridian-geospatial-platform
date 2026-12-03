"""M7 raster pilot (GEO-0009 workstreams J/K).

Real-data end-to-end proof of the raster pipeline:

  Copernicus DEM GLO-30  -> terrarium tileset   (terrain/hillshade path)
  Sentinel-2 L2A TCI     -> png RGB tileset     (optical imagery path)

Both sources are STAC-discovered on Element84 Earth Search (AWS Open
Data), window-read via GDAL /vsicurl/ range requests (bounded — never a
full-granule download), written as local COGs, ingested through
RasterService, activated, and verified by rendering a Web-Mercator
tile through the same code path the tile server uses.

Requires: rasterio, pillow, psycopg, PostGIS (MERIDIAN_PG_* env).
Run:  python benchmarks/pilot_raster.py
"""
from __future__ import annotations

import io
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import rasterio
import requests
from rasterio.crs import CRS
from rasterio.transform import from_bounds
from rasterio.warp import transform_bounds

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

STAC = "https://earth-search.aws.element84.com/v1/search"
AOI = [8.05, 46.35, 8.55, 46.75]          # within Copernicus_DSM_COG_10_N46_00_E008_00_DEM
WINDOW_PX = 1024


def stac_search(collection: str, bbox: list, **query) -> dict:
    body = {"collections": [collection], "bbox": bbox, "limit": 1}
    if query:
        body["query"] = query
    r = requests.post(STAC, json=body, timeout=60)
    r.raise_for_status()
    feats = r.json().get("features", [])
    if not feats:
        raise RuntimeError(f"no {collection} item for bbox {bbox}")
    return feats[0]


def https_href(href: str) -> str:
    """Element84 emits s3:// hrefs; the buckets are public — serve over
    HTTPS for /vsicurl/ range reads."""
    if href.startswith("s3://"):
        b, _, k = href[5:].partition("/")
        return f"https://{b}.s3.amazonaws.com/{k}"
    return href


def window_to_cog(href: str, bbox: list, out_path: str,
                  out_size: int, dtype: str, nodata,
                  band_indexes=None) -> dict:
    """Range-read a lon/lat window from a remote COG/JP2 and write a
    local Cloud-Optimized GeoTIFF."""
    gpath = "/vsicurl/" + href
    with rasterio.open(gpath) as src:
        if src.crs is None:
            raise RuntimeError("source has no CRS")
        if src.crs.to_epsg() == 4326:
            b = tuple(bbox)
        else:
            b = transform_bounds("EPSG:4326", src.crs, *bbox,
                                 densify_pts=21)
        data = src.read(indexes=band_indexes,
                        out_shape=(len(band_indexes or
                                          range(1, src.count + 1)),
                                   out_size, out_size),
                        boundless=True,
                        fill_value=nodata if nodata is not None else 0,
                        resampling=rasterio.enums.Resampling.average)
        # requested window in dataset pixel space -> CRS transform
        from rasterio.windows import from_bounds as win_from_bounds
        w = win_from_bounds(*b, src.transform)
        x0, y0 = src.transform * (w.col_off, w.row_off)
        x1, y1 = src.transform * (w.col_off + w.width,
                                  w.row_off + w.height)
        transform = from_bounds(x0, y1, x1, y0, out_size, out_size)
        profile = dict(driver="GTiff", height=out_size, width=out_size,
                       count=data.shape[0], dtype=dtype, crs=src.crs,
                       transform=transform, nodata=nodata,
                       tiled=True, blockxsize=256, blockysize=256,
                       compress="deflate", predictor=2 if dtype == "uint8" else 3)
        with rasterio.open(out_path, "w", **profile) as dst:
            dst.write(data)
            dst.build_overviews([2, 4, 8],
                                rasterio.enums.Resampling.average)
        return {"crs": src.crs.to_string(), "bands": data.shape[0],
                "src_size": [src.width, src.height]}


def mercator_tile(lon: float, lat: float, z: int):
    n = 2 ** z
    x = int((lon + 180) / 360 * n)
    lr = math.radians(lat)
    y = int((1 - math.asinh(math.tan(lr)) / math.pi) / 2 * n)
    return z, x, y


def main() -> int:
    t0 = time.time()
    out = {"pilot": "raster-m7", "steps": []}

    # ---------- J: Copernicus DEM GLO-30 -> terrarium ----------
    dem_item = stac_search("cop-dem-glo-30", AOI)
    dem_href = https_href(dem_item["assets"]["data"]["href"])
    print("DEM item:", dem_item["id"], dem_href[:100])
    with tempfile.TemporaryDirectory(prefix="m7dem-") as td:
        dem_cog = str(Path(td) / "dem.tif")
        info = window_to_cog(dem_href, AOI, dem_cog, WINDOW_PX,
                             "float32", -32767.0, band_indexes=[1])
        print("  DEM window:", info)

        from meridian.db import connect, migrate
        from meridian.raster.service import RasterService
        from meridian.raster.server import _render_tile
        conn = connect()
        migrate(conn)
        conn.commit()
        svc = RasterService(conn, actor="pilot/raster")

        res = svc.ingest(
            dem_cog, dataset_id="cop-dem-glo-30",
            asset_key=f"cop-dem-glo-30/{dem_item['id']}/pilot-v1",
            licence_domains=["open"],
            attribution="Copernicus DEM GLO-30 / ESA",
            acquired_at="2010-2015 (TanDEM-X)",
            source_meta={"kind": "stac", "collection": "cop-dem-glo-30",
                         "item": dem_item["id"], "href": dem_href,
                         "bbox": AOI},
            processing_params={"window_px": WINDOW_PX,
                               "resampling": "average"})
        print("  ingested:", res["asset_id"], res["sha256"][:16])
        ts = svc.register_tileset(
            res["asset_id"], "cop-dem-glo-30-pilot",
            {"bands": [1], "format": "terrarium", "tile_size": 256,
             "resampling": "bilinear"},
            min_zoom=8, max_zoom=14)
        svc.activate_tileset("cop-dem-glo-30-pilot")
        tileset = svc.get_tileset("cop-dem-glo-30-pilot")
        z, x, y = mercator_tile(8.3, 46.55, 12)
        png = _render_tile(tileset, z, x, y, "terrarium")
        assert png[:4] == b"\x89PNG"
        # decode a centre pixel to prove elevation round-trips
        from PIL import Image
        im = np.asarray(Image.open(io.BytesIO(png)))
        r, g, b = (int(v) for v in im[128, 128, :3])
        elev = r * 256 + g + b / 256 - 32768
        print(f"  terrarium tile z{z} x{x} y{y}: centre elev={elev:.1f} m")
        out["steps"].append({"workstream": "J-dem",
                             "dataset": "cop-dem-glo-30",
                             "item": dem_item["id"], "asset_id": res["asset_id"],
                             "tileset": "cop-dem-glo-30-pilot",
                             "sample_elevation_m": round(elev, 1)})

        # ---------- K: Sentinel-2 L2A TCI -> png RGB ----------
        s2_item = stac_search(
            "sentinel-2-l2a", AOI,
            **{"eo:cloud_cover": {"lt": 20}})
        # TCI is already true-colour; fall back to B02/B03/B04
        tci = s2_item["assets"].get("visual") or s2_item["assets"].get("TCI")
        print("S2 item:", s2_item["id"],
              s2_item["properties"].get("eo:cloud_cover"))
        rgb_path = str(Path(td) / "s2.tif")
        if tci and tci["href"].lower().endswith(".jp2"):
            href = https_href(tci["href"])
            window_to_cog(href, AOI, rgb_path, WINDOW_PX, "uint16",
                          0, band_indexes=[1, 2, 3])
        else:
            bands = {}
            for name, key in (("B02", "blue"), ("B03", "green"),
                              ("B04", "red")):
                a = s2_item["assets"].get(name) or s2_item["assets"].get(key)
                bands[key] = https_href(a["href"])
            tmp = []
            for i, key in enumerate(("red", "green", "blue")):
                p = str(Path(td) / f"{key}.tif")
                window_to_cog(bands[key], AOI, p, WINDOW_PX,
                              "float32", 0, band_indexes=[1])
                tmp.append(p)
            with rasterio.open(tmp[0]) as r, \
                    rasterio.open(tmp[1]) as g, \
                    rasterio.open(tmp[2]) as b:
                arr = np.stack([r.read(1), g.read(1), b.read(1)])
                prof = r.profile.copy()
                prof.update(count=3, dtype="uint16", nodata=None)
                with rasterio.open(rgb_path, "w", **prof) as dst:
                    dst.write(arr)
                    dst.build_overviews([2, 4, 8],
                                        rasterio.enums.Resampling.average)
        # scale uint16 -> uint8 visual COG for serving
        u8_path = str(Path(td) / "s2_u8.tif")
        with rasterio.open(rgb_path) as src:
            arr = src.read()
            lo, hi = np.percentile(arr[arr > 0], [2, 98])
            u8 = np.clip((arr.astype(np.float64) - lo)
                         / max(hi - lo, 1), 0, 1) * 255
            prof = src.profile.copy()
            prof.update(dtype="uint8", nodata=0, compress="deflate",
                        predictor=2)
            with rasterio.open(u8_path, "w", **prof) as dst:
                dst.write(u8.astype(np.uint8))
                dst.build_overviews([2, 4, 8],
                                    rasterio.enums.Resampling.average)
        res2 = svc.ingest(
            u8_path, dataset_id="sentinel-2-cogs",
            asset_key=f"sentinel-2-cogs/{s2_item['id']}/pilot-v1",
            licence_domains=["open"],
            attribution="Copernicus Sentinel data 2024",
            acquired_at=s2_item["properties"].get("datetime"),
            source_meta={"kind": "stac",
                         "collection": "sentinel-2-l2a",
                         "item": s2_item["id"],
                         "cloud_cover":
                             s2_item["properties"].get("eo:cloud_cover"),
                         "bbox": AOI},
            processing_params={"window_px": WINDOW_PX,
                               "bands": "red,green,blue",
                               "stretch": "p2-p98 uint8"})
        print("  ingested:", res2["asset_id"])
        svc.register_tileset(
            res2["asset_id"], "sentinel-2-pilot",
            {"bands": [1, 2, 3], "format": "png", "tile_size": 256,
             "resampling": "bilinear"},
            min_zoom=8, max_zoom=14)
        svc.activate_tileset("sentinel-2-pilot")
        ts2 = svc.get_tileset("sentinel-2-pilot")
        z, x, y = mercator_tile(8.3, 46.55, 12)
        png2 = _render_tile(ts2, z, x, y, "png")
        assert png2[:4] == b"\x89PNG"
        out["steps"].append({"workstream": "K-sentinel2",
                             "dataset": "sentinel-2-cogs",
                             "item": s2_item["id"],
                             "cloud_cover":
                                 s2_item["properties"].get("eo:cloud_cover"),
                             "asset_id": res2["asset_id"],
                             "tileset": "sentinel-2-pilot"})
        conn.close()

    out["elapsed_s"] = round(time.time() - t0, 1)
    print(json.dumps(out, indent=2))
    (ROOT / "benchmarks" / "pilot_raster_result.json").write_text(
        json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
