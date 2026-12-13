#!/usr/bin/env python3
"""Benchmark Python Counter tile_xy vs Rust aggregate-cells CLI.

No database. Research only — production coverage remains SQL.
"""
from __future__ import annotations

import json
import math
import random
import subprocess
import time
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_LAT = 85.0511287798


def _geo_bin() -> Path | None:
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


def _tile_xy(lon: float, lat: float, zoom: int) -> tuple[int, int]:
    n = 2 ** zoom
    lon = max(-180.0, min(180.0, lon))
    lat = max(-MAX_LAT, min(MAX_LAT, lat))
    x = int(math.floor((lon + 180.0) / 360.0 * n))
    r = math.radians(lat)
    y = int(math.floor(
        (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * n))
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))


def _agg_py(points, zoom):
    cells = Counter()
    oor = 0
    for lon, lat in points:
        if abs(lat) > MAX_LAT:
            oor += 1
            continue
        cells[_tile_xy(lon, lat, zoom)] += 1
    return cells, oor


def main() -> None:
    geo = _geo_bin()
    if geo is None:
        raise SystemExit("meridian-geo release binary required")

    rng = random.Random(42)
    n = 50_000
    points = [
        (rng.uniform(-180, 180), rng.uniform(-85, 85)) for _ in range(n)
    ]
    # Sprinkle a few polar OOR samples.
    points.extend((0.0, 89.0 + i * 0.01) for i in range(10))
    zoom = 8

    t0 = time.perf_counter()
    py_cells, py_oor = _agg_py(points, zoom)
    py_s = time.perf_counter() - t0

    payload = json.dumps([[lon, lat] for lon, lat in points])
    t1 = time.perf_counter()
    out = subprocess.check_output(
        [str(geo), "aggregate-cells", "--zoom", str(zoom)],
        input=payload.encode(),
    )
    rust_s = time.perf_counter() - t1
    data = json.loads(out)
    rust_cells = {(c["x"], c["y"]): c["count"] for c in data["cells"]}

    report = {
        "date": date.today().isoformat(),
        "n_points": len(points),
        "zoom": zoom,
        "python_s": round(py_s, 4),
        "rust_cli_s": round(rust_s, 4),
        "python_cells": len(py_cells),
        "rust_cells": data["cell_count"],
        "python_oor": py_oor,
        "rust_oor": data["out_of_range"],
        "parity_ok": rust_cells == dict(py_cells) and data["out_of_range"] == py_oor,
        "note": "CLI includes JSON parse/spawn; in-process FFI would be faster. "
                "Research only.",
    }
    dest = ROOT / "benchmarks" / "results" / (
        f"aggregate_cells_py_vs_rust_{date.today().isoformat()}.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"wrote {dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
