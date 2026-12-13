#!/usr/bin/env python3
"""Throughput: Shapely LineString.simplify vs Rust bench-simplify-rdp."""
from __future__ import annotations

import json
import math
import os
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    points = int(os.environ.get("BENCH_POINTS", "50000"))
    iters = int(os.environ.get("BENCH_ITERS", "20"))
    tol = float(os.environ.get("BENCH_TOL", "0.5"))

    pts = []
    for i in range(points):
        t = float(i)
        noise = ((i % 17) - 8) * 0.05
        pts.append((t, math.sin(t * 0.01) * 10.0 + noise))

    try:
        from shapely.geometry import LineString
    except ImportError:
        print(json.dumps({"ok": False, "error": "shapely missing"}))
        return 1

    line = LineString(pts)
    line.simplify(tol, preserve_topology=False)  # warmup
    t0 = time.perf_counter()
    out_len = 0
    for _ in range(iters):
        out_len = len(line.simplify(tol, preserve_topology=False).coords)
    py_s = time.perf_counter() - t0
    py_pps = (points * iters) / py_s

    bin_path = os.environ.get("MERIDIAN_GEO_BIN")
    if not bin_path:
        for p in (
            ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
            ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ):
            if p.is_file():
                bin_path = str(p)
                break
    rust = None
    if bin_path:
        raw = subprocess.check_output(
            [bin_path, "bench-simplify-rdp",
             "--points", str(points), "--iters", str(iters), "--tol", str(tol)],
            text=True,
        )
        rust = json.loads(raw)

    report = {
        "points": points,
        "iters": iters,
        "tol": tol,
        "python": {
            "elapsed_s": round(py_s, 4),
            "points_per_s": round(py_pps),
            "out_len": out_len,
        },
        "rust": rust,
    }
    if rust and rust.get("points_per_s"):
        report["speedup_rust_over_py"] = round(
            rust["points_per_s"] / py_pps, 2)
    out = ROOT / "benchmarks" / "results" / (
        f"simplify_rdp_py_vs_rust_{time.strftime('%Y-%m-%d')}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
