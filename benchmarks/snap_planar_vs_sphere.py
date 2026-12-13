#!/usr/bin/env python3
"""Compare planar equirectangular snap vs Rust sphere closest-on-segment.

No database. Writes JSON under benchmarks/results/. Research only —
does not change OfflineRoutingService.
"""
from __future__ import annotations

import json
import math
import subprocess
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _geo_bin() -> Path | None:
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


def _planar_snap(coords, lon, lat):
    """Mirror of meridian.routing.offline._snap_on_coords (distance only)."""
    m_per_deg = 111_320.0
    kx = m_per_deg * math.cos(math.radians(lat))
    ky = m_per_deg
    pts = [((c[0] - lon) * kx, (c[1] - lat) * ky) for c in coords]
    best = None
    for i in range(1, len(pts)):
        ax, ay = pts[i - 1]
        bx, by = pts[i]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / l2))
        qx, qy = ax + t * dx, ay + t * dy
        d = math.hypot(qx, qy)
        if best is None or d < best:
            best = d
    return best


def _rust_xt(bin_path: Path, a, b, p):
    out = subprocess.check_output(
        [str(bin_path), "cross-track",
         "--lon-a", str(a[0]), "--lat-a", str(a[1]),
         "--lon-b", str(b[0]), "--lat-b", str(b[1]),
         "--lon-p", str(p[0]), "--lat-p", str(p[1])],
        text=True,
    )
    data = json.loads(out)
    # Distance from p to closest-on-segment ≈ |cross_track| when projection
    # falls on the segment; otherwise endpoint distance — use haversine to
    # closest point returned by CLI.
    c = data["closest"]
    from meridian.search.rank import _haversine_m
    return abs(data["cross_track_m"]), _haversine_m(
        p[0], p[1], c["lon"], c["lat"])


def main() -> None:
    geo = _geo_bin()
    if geo is None:
        raise SystemExit("meridian-geo release binary required")

    # Synthetic DE-ish corridors + polar stress.
    cases = [
        {"name": "de_ns", "a": (-75.55, 39.75), "b": (-75.52, 39.16),
         "p": (-75.53, 39.50)},
        {"name": "de_ew", "a": (-75.60, 39.70), "b": (-75.40, 39.70),
         "p": (-75.50, 39.71)},
        {"name": "equator", "a": (0.0, 0.0), "b": (1.0, 0.0),
         "p": (0.5, 0.01)},
        {"name": "high_lat", "a": (10.0, 65.0), "b": (11.0, 65.0),
         "p": (10.5, 65.05)},
        # Polar stress: planar equirectangular error grows with latitude.
        {"name": "polar_75", "a": (20.0, 75.0), "b": (22.0, 75.0),
         "p": (21.0, 75.08)},
        {"name": "polar_85", "a": (-40.0, 85.0), "b": (-38.0, 85.0),
         "p": (-39.0, 85.05)},
        # Long E-W at mid-lat after densify would still use single segment here;
        # keep a short high-lat diagonal for mixed bearing stress.
        {"name": "polar_diag", "a": (0.0, 70.0), "b": (2.0, 71.0),
         "p": (1.0, 70.6)},
    ]

    rows = []
    t0 = time.perf_counter()
    for c in cases:
        a, b, p = c["a"], c["b"], c["p"]
        planar = _planar_snap([a, b], p[0], p[1])
        xt_abs, sphere_d = _rust_xt(geo, a, b, p)
        rows.append({
            "name": c["name"],
            "planar_m": planar,
            "sphere_closest_m": sphere_d,
            "cross_track_abs_m": xt_abs,
            "delta_m": sphere_d - planar,
        })
    elapsed = time.perf_counter() - t0

    out = {
        "date": date.today().isoformat(),
        "binary": str(geo.relative_to(ROOT)),
        "elapsed_s": round(elapsed, 4),
        "note": "Research only; offline snap remains planar.",
        "cases": rows,
        "max_abs_delta_m": max(abs(r["delta_m"]) for r in rows),
    }
    dest = ROOT / "benchmarks" / "results" / f"snap_planar_vs_sphere_{date.today().isoformat()}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    print(f"wrote {dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
