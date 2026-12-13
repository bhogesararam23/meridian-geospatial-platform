#!/usr/bin/env python3
"""Bench exact vs radius_bbox-prefiltered point-in-radius.

Research only — does not change production search SQL.
"""
from __future__ import annotations

import json
import random
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import filter_points_in_radius  # noqa: E402


def main() -> None:
    rng = random.Random(42)
    n = 50_000
    pts = [[rng.uniform(-180, 180), rng.uniform(-60, 60)] for _ in range(n)]
    lon, lat, r = -75.55, 39.75, 50_000.0

    t0 = time.perf_counter()
    exact = filter_points_in_radius(pts, lon, lat, r)
    t_exact = time.perf_counter() - t0

    t1 = time.perf_counter()
    fast = filter_points_in_radius(pts, lon, lat, r, prefilter=True)
    t_fast = time.perf_counter() - t1

    out = {
        "date": date.today().isoformat(),
        "n_points": n,
        "radius_m": r,
        "center": [lon, lat],
        "hits": len(exact),
        "exact_s": round(t_exact, 4),
        "prefilter_s": round(t_fast, 4),
        "speedup": round(t_exact / t_fast, 2) if t_fast else None,
        "results_equal": exact == fast,
        "note": "Research; production nearby search remains PostGIS.",
    }
    dest = ROOT / "benchmarks" / "results" / (
        f"filter_radius_prefilter_{date.today().isoformat()}.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    print(f"wrote {dest.relative_to(ROOT)}")
    if not out["results_equal"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
