#!/usr/bin/env python3
"""Baseline: mapbox_vector_tile encode throughput (Python).

Synthetic polygons in MVT coordinate space. Results go under
benchmarks/results/. Used as the bar before a Rust MVT encoder trial.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    import mapbox_vector_tile as mvt

    features = []
    for i in range(200):
        x0 = (i % 20) * 100
        y0 = (i // 20) * 100
        ring = [[x0, y0], [x0 + 80, y0], [x0 + 80, y0 + 80],
                [x0, y0 + 80], [x0, y0]]
        features.append({
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {"id": i, "name": f"f{i}"},
        })
    layers = [{"name": "places", "version": 2, "features": features}]

    # warmup
    mvt.encode(layers)
    n = 200
    t0 = time.perf_counter()
    total = 0
    for _ in range(n):
        total += len(mvt.encode(layers))
    elapsed = time.perf_counter() - t0
    out = {
        "benchmark": "mvt_encode_python_mapbox_vector_tile",
        "date": "2026-12-13",
        "features_per_tile": len(features),
        "encodes": n,
        "elapsed_s": round(elapsed, 4),
        "encodes_per_s": round(n / elapsed, 1),
        "mean_bytes": round(total / n, 1),
        "notes": "Synthetic MVT coords; not a Meridian release tile.",
    }
    path = ROOT / "benchmarks/results/mvt_encode_python_baseline_2026-12-13.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
