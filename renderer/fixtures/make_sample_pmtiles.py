#!/usr/bin/env python3
"""Regenerate renderer/fixtures/sample.pmtiles deterministically.

Builds a minimal PMTiles v3 archive with five MVT tiles (z0 + z1)
covering the whole world. Each tile contains one Point feature in a
layer named "fixture" with properties {"name": "t<z>-<x>-<y>"} — exactly
what renderer/test/pmtiles.test.mjs asserts.

Requires the backend deps:  pip install pmtiles mapbox-vector-tile
Run from repo root:  python renderer/fixtures/make_sample_pmtiles.py
"""
import gzip
import io
import sys
from pathlib import Path

import mapbox_vector_tile as mvt
from pmtiles.tile import zxy_to_tileid, TileType, Compression
from pmtiles.writer import Writer

OUT = Path(__file__).resolve().parent / "sample.pmtiles"


def _tile_mvt(z: int, x: int, y: int) -> bytes:
    return mvt.encode([{
        "name": "fixture", "version": 2, "extent": 4096,
        "features": [{
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [2048, 2048]},
            "properties": {"name": f"t{z}-{x}-{y}"},
        }],
    }])


def main() -> None:
    tiles = [(0, 0, 0)] + [(1, x, y) for x in (0, 1) for y in (0, 1)]
    buf = io.BytesIO()
    w = Writer(buf)
    for z, x, y in sorted(tiles):
        # gzip with mtime=0 -> byte-deterministic output
        w.write_tile(zxy_to_tileid(z, x, y),
                     gzip.compress(_tile_mvt(z, x, y), mtime=0))
    header = {
        "version": 3,
        "tile_compression": Compression.GZIP,
        "tile_type": TileType.MVT,
        "min_zoom": 0, "max_zoom": 1,
        # web-mercator whole-world bounds in e7 degrees
        "min_lon_e7": -1800000000, "max_lon_e7": 1800000000,
        "min_lat_e7": -850511287, "max_lat_e7": 850511287,
        "center_zoom": 0, "center_lon_e7": 0, "center_lat_e7": 0,
    }
    w.finalize(header, {"name": "fixture", "format": "pbf",
                        "type": "overlay"})
    OUT.write_bytes(buf.getvalue())
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    sys.exit(main())
