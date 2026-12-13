#!/usr/bin/env python3
"""Count web-mercator XYZ cells covering Delaware bbox (H3 comparison baseline).

No H3 dependency — establishes the CURRENT grid size before any optional
hex index experiment (`docs/research/SPATIAL_INDEX_H3_S2.md`).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Approx Delaware land bbox (WGS84)
DE_BBOX = (-75.8, 38.45, -75.05, 39.85)


def lonlat_to_tile(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2**z
    x = int((lon + 180.0) / 360.0 * n)
    lat_r = math.radians(lat)
    y = int((1.0 - math.log(math.tan(lat_r) + 1.0 / math.cos(lat_r)) / math.pi) / 2.0 * n)
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))


def cells_for_bbox(bbox: tuple[float, float, float, float], z: int) -> dict:
    min_lon, min_lat, max_lon, max_lat = bbox
    x0, y1 = lonlat_to_tile(min_lon, min_lat, z)  # south-west → higher y in TMS-ish
    x1, y0 = lonlat_to_tile(max_lon, max_lat, z)
    xs = sorted({x0, x1})
    ys = sorted({y0, y1})
    # Inclusive rectangle of tiles
    x_lo, x_hi = min(xs), max(xs)
    y_lo, y_hi = min(ys), max(ys)
    count = (x_hi - x_lo + 1) * (y_hi - y_lo + 1)
    return {
        "zoom": z,
        "x_range": [x_lo, x_hi],
        "y_range": [y_lo, y_hi],
        "cell_count": count,
    }


def main() -> int:
    rows = [cells_for_bbox(DE_BBOX, z) for z in range(0, 12)]
    out = {
        "bbox": list(DE_BBOX),
        "note": "Inclusive XYZ tile count for DE bbox; baseline before H3 experiment",
        "by_zoom": rows,
    }
    path = ROOT / "benchmarks/results/xyz_cell_count_de_2026-12-13.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
