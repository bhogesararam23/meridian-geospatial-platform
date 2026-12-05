#!/usr/bin/env python3
"""Regenerate renderer/fixtures/scene.pmtiles deterministically (GEO-0011 M9-F).

A small, REAL-coordinate scene for browser visual/label regression:
  places   points  name, population (approximate, used only for label priority)
  regions  polygons (rough boxes, not authoritative borders)
  roads    one line Zürich–Bern–Genève (straight segments)
Zooms 3 (world, sparse) and 6 (Alps) so both test views use native tiles.
Populations are approximate round figures — they only need the right ORDER.

Requires: pip install pmtiles mapbox-vector-tile shapely
Run from repo root:  python renderer/fixtures/make_scene_pmtiles.py
"""
import gzip
import io
import math
import sys
from pathlib import Path

import mapbox_vector_tile as mvt
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer
from shapely.geometry import LineString, Point, Polygon, box

OUT = Path(__file__).resolve().parent / "scene.pmtiles"
R = 20037508.342789244

PLACES = [  # name, lon, lat, population
    # Swiss plateau cluster: dense, so labels must collide at z6
    ("Zürich", 8.5417, 47.3769, 402762), ("Winterthur", 8.7237, 47.5001, 114220),
    ("Baden", 8.3069, 47.4733, 19000), ("Zug", 8.5174, 47.1662, 30000),
    ("Luzern", 8.3093, 47.0502, 82000), ("Schaffhausen", 8.6338, 47.6973, 36000),
    ("Uster", 8.7208, 47.3471, 36000), ("Dübendorf", 8.6186, 47.3972, 28000),
    ("Wädenswil", 8.6686, 47.2297, 21000), ("Rapperswil", 8.8227, 47.2266, 9000),
    ("Wetzikon", 8.8, 47.3226, 25000), ("Bülach", 8.5413, 47.5214, 21000),
    ("Aarau", 8.0444, 47.3925, 21000), ("Frauenfeld", 8.8988, 47.5569, 25000),
    ("Bern", 7.4474, 46.948, 133883), ("Basel", 7.5886, 47.5596, 171000),
    ("Genève", 6.1432, 46.2044, 203856), ("Lausanne", 6.6323, 46.5197, 139000),
    ("St. Gallen", 9.3767, 47.4245, 75000), ("Lugano", 8.9511, 46.0037, 63000),
    ("Milano", 9.19, 45.4642, 1371498), ("Torino", 7.6869, 45.0703, 870000),
    ("Stuttgart", 9.1829, 48.7758, 626275), ("München", 11.582, 48.1351, 1260391),
    ("Lyon", 4.8357, 45.764, 513275), ("Strasbourg", 7.7521, 48.5734, 277000),
    # multi-script labels for the world view
    ("東京", 139.6917, 35.6895, 13960000), ("서울", 126.978, 37.5665, 9776000),
    ("กรุงเทพมหานคร", 100.5018, 13.7563, 8305000), ("القاهرة", 31.2357, 30.0444, 9540000),
    ("ירושלים", 35.2137, 31.7683, 936000), ("Αθήνα", 23.7275, 37.9838, 664046),
    ("Москва", 37.6173, 55.7558, 10381222), ("दिल्ली", 77.2090, 28.6139, 16787941),
    ("თბილისი", 44.7930, 41.7151, 1118000), ("Երևան", 44.5090, 40.1792, 1092000),
    ("Reykjavík", -21.9426, 64.1466, 131136),
]
REGIONS = [
    ("CH", [(5.96, 45.82), (10.49, 45.82), (10.49, 47.81), (5.96, 47.81)]),
    ("N-IT", [(6.6, 44.0), (13.0, 44.0), (13.0, 46.4), (6.6, 46.4)]),
    ("S-DE", [(7.5, 47.6), (13.8, 47.6), (13.8, 50.0), (7.5, 50.0)]),
]
ROAD = [(8.5417, 47.3769), (7.4474, 46.948), (6.1432, 46.2044)]


def merc(lon, lat):
    x = lon * R / 180.0
    y = math.log(math.tan((90 + lat) * math.pi / 360.0)) * R / math.pi
    return x, y


def tile_box(z, x, y):
    s = 2 * R / 2 ** z
    return (-R + x * s, R - (y + 1) * s, -R + (x + 1) * s, R - y * s)


def tiles_for(z, geoms):
    """{(x,y): [(layer, shapely geometry, props)]} for every tile a geometry touches."""
    n = 2 ** z
    out = {}
    for layer, g, props in geoms:
        minx, miny, maxx, maxy = g.bounds
        s = 2 * R / n
        x0, x1 = int((minx + R) // s), int((maxx + R) // s)
        y0, y1 = int((R - maxy) // s), int((R - miny) // s)
        for x in range(max(0, x0), min(n - 1, x1) + 1):
            for y in range(max(0, y0), min(n - 1, y1) + 1):
                clip = g.intersection(box(*tile_box(z, x, y)))
                if not clip.is_empty:
                    out.setdefault((x, y), []).append((layer, clip, props))
    return out


def encode(z, x, y, items):
    bb = tile_box(z, x, y)
    layers = {}
    for layer, g, props in items:
        layers.setdefault(layer, []).append({"geometry": g.wkb, "properties": props})
    return mvt.encode([{"name": n, "features": f} for n, f in sorted(layers.items())],
                      default_options={"quantize_bounds": bb, "extents": 4096})


def main() -> None:
    geoms = []
    for name, lon, lat, pop in PLACES:
        geoms.append(("places", Point(*merc(lon, lat)), {"name": name, "population": pop}))
    for name, ring in REGIONS:
        geoms.append(("regions", Polygon([merc(*p) for p in ring]), {"name": name}))
    geoms.append(("roads", LineString([merc(*p) for p in ROAD]), {"name": "A1"}))
    allt = {}
    for z in (3, 6):
        for (x, y), items in tiles_for(z, geoms).items():
            allt[(z, x, y)] = encode(z, x, y, items)
    buf = io.BytesIO()
    w = Writer(buf)
    for (z, x, y), data in sorted(allt.items(), key=lambda kv: zxy_to_tileid(*kv[0])):
        w.write_tile(zxy_to_tileid(z, x, y), gzip.compress(data, mtime=0))
    w.finalize({"version": 3, "tile_compression": Compression.GZIP, "tile_type": TileType.MVT,
                "min_zoom": 3, "max_zoom": 6,
                "min_lon_e7": -1800000000, "max_lon_e7": 1800000000,
                "min_lat_e7": -850511287, "max_lat_e7": 850511287,
                "center_zoom": 6, "center_lon_e7": 85400000, "center_lat_e7": 473800000},
               {"name": "scene", "format": "pbf", "type": "overlay"})
    OUT.write_bytes(buf.getvalue())
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes, {len(allt)} tiles)")


if __name__ == "__main__":
    sys.exit(main())
