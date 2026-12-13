#!/usr/bin/env python3
"""Compare geohash cell cardinality vs Web Mercator XYZ for a bbox.

Research only — does not change Meridian coverage indexing (XYZ remains).
Uses an in-process geohash encoder mirrored from meridian-geo; spot-checks
a few points against the Rust CLI when available.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

WEST, SOUTH, EAST, NORTH = -75.8, 38.4, -75.0, 39.9
BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"


def _geo_bin() -> str | None:
    env = os.environ.get("MERIDIAN_GEO_BIN")
    if env and Path(env).is_file():
        return env
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if p.is_file():
            return str(p)
    return None


def geohash_encode(lon: float, lat: float, precision: int) -> str:
    lat_int = [-90.0, 90.0]
    lon_int = [-180.0, 180.0]
    geohash = []
    bit = 0
    ch = 0
    even = True
    while len(geohash) < precision:
        if even:
            mid = (lon_int[0] + lon_int[1]) / 2.0
            if lon >= mid:
                ch |= 1 << (4 - bit)
                lon_int[0] = mid
            else:
                lon_int[1] = mid
        else:
            mid = (lat_int[0] + lat_int[1]) / 2.0
            if lat >= mid:
                ch |= 1 << (4 - bit)
                lat_int[0] = mid
            else:
                lat_int[1] = mid
        even = not even
        if bit < 4:
            bit += 1
        else:
            geohash.append(BASE32[ch])
            bit = 0
            ch = 0
    return "".join(geohash)


def xyz_cells(z: int) -> set[tuple[int, int]]:
    n = 2 ** z
    max_lat = 85.0511287798

    def tile(lon, lat):
        lon = max(-180.0, min(180.0, lon))
        lat = max(-max_lat, min(max_lat, lat))
        x = int(min(n - 1, max(0, math.floor((lon + 180) / 360 * n))))
        r = math.radians(lat)
        y = int(min(n - 1, max(0, math.floor(
            (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n))))
        return x, y

    step = max((EAST - WEST) / 200, (NORTH - SOUTH) / 200)
    cells = set()
    lon = WEST
    while lon <= EAST + 1e-12:
        lat = SOUTH
        while lat <= NORTH + 1e-12:
            cells.add(tile(lon, lat))
            lat += step
        lon += step
    return cells


def geohash_cells(precision: int) -> set[str]:
    step = max((EAST - WEST) / 200, (NORTH - SOUTH) / 200)
    cells = set()
    lon = WEST
    while lon <= EAST + 1e-12:
        lat = SOUTH
        while lat <= NORTH + 1e-12:
            cells.add(geohash_encode(lon, lat, precision))
            lat += step
        lon += step
    return cells


def main() -> int:
    bin_path = _geo_bin()
    spot = []
    if bin_path:
        for lon, lat, p in ((-75.5, 39.0, 6), (10.40744, 57.64911, 11)):
            raw = subprocess.check_output(
                [bin_path, "geohash-encode",
                 "--lon", str(lon), "--lat", str(lat),
                 "--precision", str(p)],
                text=True,
            )
            rust = json.loads(raw)["geohash"]
            py = geohash_encode(lon, lat, p)
            spot.append({"lon": lon, "lat": lat, "p": p,
                         "python": py, "rust": rust, "match": py == rust})
    report = {
        "bbox": [WEST, SOUTH, EAST, NORTH],
        "xyz": {},
        "geohash": {},
        "spot_checks": spot,
        "note": "Sampling-based cardinality; research comparison only. XYZ remains coverage index.",
    }
    t0 = time.perf_counter()
    for z in (7, 8, 9, 10, 11):
        report["xyz"][str(z)] = len(xyz_cells(z))
    for p in (5, 6, 7, 8):
        report["geohash"][str(p)] = len(geohash_cells(p))
    report["elapsed_s"] = round(time.perf_counter() - t0, 3)
    report["spot_ok"] = all(s["match"] for s in spot) if spot else None
    out = ROOT / "benchmarks" / "results" / (
        f"geohash_vs_xyz_de_{time.strftime('%Y-%m-%d')}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"wrote {out}")
    return 0 if report.get("spot_ok") is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())
