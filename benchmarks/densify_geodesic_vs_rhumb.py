#!/usr/bin/env python3
"""Compare geodesic vs rhumb densify vertex counts and step lengths.

Research only — does not change production geometry pipelines.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from meridian.search.bboxutil import (  # noqa: E402
    densify_geodesic, densify_rhumb, rhumb_distance_m,
)
from meridian.search.rank import _haversine_m  # noqa: E402


def _max_step(coords, dist_fn) -> float:
    if len(coords) < 2:
        return 0.0
    return max(
        dist_fn(a[0], a[1], b[0], b[1])
        for a, b in zip(coords, coords[1:], strict=False))


def main() -> None:
    step = 25_000.0
    cases = [
        ("equator_ew", [[0.0, 0.0], [2.0, 0.0]]),
        ("midlat_ew", [[0.0, 45.0], [2.0, 45.0]]),
        ("highlat_ew", [[10.0, 70.0], [12.0, 70.0]]),
        ("diagonal", [[-75.55, 39.75], [-74.0, 40.7]]),
    ]
    rows = []
    t0 = time.perf_counter()
    for name, coords in cases:
        gc = densify_geodesic(coords, step)
        rh = densify_rhumb(coords, step)
        rows.append({
            "name": name,
            "input_vertices": len(coords),
            "geodesic_vertices": len(gc),
            "rhumb_vertices": len(rh),
            "geodesic_max_step_m": _max_step(gc, _haversine_m),
            "rhumb_max_step_m": _max_step(rh, rhumb_distance_m),
            "vertex_delta": len(gc) - len(rh),
        })
    elapsed = time.perf_counter() - t0
    out = {
        "date": date.today().isoformat(),
        "max_step_m": step,
        "elapsed_s": round(elapsed, 4),
        "note": "Research densify comparison; PostGIS/Shapely remain production.",
        "cases": rows,
    }
    dest = ROOT / "benchmarks" / "results" / (
        f"densify_geodesic_vs_rhumb_{date.today().isoformat()}.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    print(f"wrote {dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
