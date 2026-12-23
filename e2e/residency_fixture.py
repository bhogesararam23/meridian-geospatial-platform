#!/usr/bin/env python3
"""Generate a synthetic PMTiles fixture for renderer residency measurement (#131).

NOT real geographic data: a deterministic grid of point features ("place"
layer) inside a Switzerland-ish lon/lat box, zooms 3-10, so the browser
renderer has enough decoded tiles to exercise its LRU tile cache and JS heap.

Requires: pip install pmtiles mapbox-vector-tile
Usage:  python e2e/residency_fixture.py <output.pmtiles>
        RESIDENCY_FEATURES_PER_TILE=400 python e2e/residency_fixture.py out.pmtiles
"""
import gzip
import io
import math
import os
import random
import struct
import sys
from pathlib import Path

import mapbox_vector_tile as mvt
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import Writer

R = 20037508.342789244

# lon/lat bbox (degrees) — roughly the Alpine arc used by the mock E2E.
LON0, LON1 = 5.5, 10.5
LAT0, LAT1 = 45.3, 48.2
ZMIN, ZMAX = 3, 10
FEATURES_PER_TILE = int(os.environ.get("RESIDENCY_FEATURES_PER_TILE", "200"))


def merc(lon, lat):
    x = lon * R / 180.0
    y = math.log(math.tan((90 + lat) * math.pi / 360.0)) * R / math.pi
    return x, y


def tile_box(z, x, y):
    n = 2 ** z
    s = 2 * R / n
    return (-R + x * s, R - (y + 1) * s, -R + (x + 1) * s, R - y * s)


def wkb_point(x, y):
    # little-endian WKB Point
    return struct.pack("<BI2d", 1, 1, x, y)


def tile_range(z):
    """(x0, x1, y0, y1) of XYZ tiles intersecting the bbox at zoom z."""
    n = 2 ** z
    x0 = max(0, min(n - 1, int((LON0 + 180) / 360 * n)))
    x1 = max(0, min(n - 1, int((LON1 + 180) / 360 * n)))
    # web-mercator y from lat
    def ty(lat):
        lat = max(-85.05112878, min(85.05112878, lat))
        s = math.sin(math.radians(lat))
        return int((0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n)
    y0 = max(0, min(n - 1, ty(LAT1)))
    y1 = max(0, min(n - 1, ty(LAT0)))
    return x0, x1, y0, y1


def main():
    out = Path(sys.argv[1])
    tiles = {}
    ntiles = 0
    for z in range(ZMIN, ZMAX + 1):
        x0, x1, y0, y1 = tile_range(z)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                bb = tile_box(z, x, y)
                rng = random.Random((z << 24) ^ (x << 12) ^ y)
                feats = []
                for i in range(FEATURES_PER_TILE):
                    fx = rng.uniform(bb[0], bb[2])
                    fy = rng.uniform(bb[1], bb[3])
                    feats.append({
                        "geometry": wkb_point(fx, fy),
                        "properties": {
                            "name": f"r{z}-{i % 97}",
                            "population": rng.randrange(100, 900000),
                            "kind": "bench",
                        },
                    })
                data = mvt.encode(
                    [{"name": "place", "features": feats}],
                    default_options={"quantize_bounds": bb, "extents": 4096})
                tiles[zxy_to_tileid(z, x, y)] = gzip.compress(data, mtime=0)
                ntiles += 1
    buf = io.BytesIO()
    w = Writer(buf)
    for tid in sorted(tiles):
        w.write_tile(tid, tiles[tid])
    w.finalize(
        {"version": 3, "tile_compression": Compression.GZIP,
         "tile_type": TileType.MVT,
         "min_zoom": ZMIN, "max_zoom": ZMAX,
         "min_lon_e7": int(LON0 * 1e7), "max_lon_e7": int(LON1 * 1e7),
         "min_lat_e7": int(LAT0 * 1e7), "max_lat_e7": int(LAT1 * 1e7),
         "center_zoom": 7,
         "center_lon_e7": int(((LON0 + LON1) / 2) * 1e7),
         "center_lat_e7": int(((LAT0 + LAT1) / 2) * 1e7)},
        {"name": "residency-bench", "format": "pbf", "type": "overlay"})
    out.write_bytes(buf.getvalue())
    print(f"wrote {out} ({out.stat().st_size} bytes, {ntiles} tiles, "
          f"{FEATURES_PER_TILE} features/tile, z{ZMIN}-{ZMAX})")


if __name__ == "__main__":
    sys.exit(main())
