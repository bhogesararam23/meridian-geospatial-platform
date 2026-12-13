#!/usr/bin/env python3
"""Compare Python vs Rust demo MVT encodes (structural decode)."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _features(n=5):
    feats = []
    for i in range(n):
        x0, y0 = i * 100, i * 50
        ring = [[x0, y0], [x0 + 40, y0], [x0 + 40, y0 + 40],
                [x0, y0 + 40], [x0, y0]]
        feats.append({
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {"name": f"f{i}"},
        })
    return feats


def main() -> int:
    import mapbox_vector_tile as mvt

    n = 5
    layers = [{"name": "places", "version": 2, "features": _features(n)}]
    py_bytes = mvt.encode(layers)
    py_decoded = mvt.decode(py_bytes)

    rust_bytes = None
    bin_path = os.environ.get("MERIDIAN_GEO_BIN")
    if not bin_path:
        for p in (
            ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
            ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ):
            if p.is_file():
                bin_path = str(p)
                break
    if bin_path:
        rust_bytes = subprocess.check_output(
            [bin_path, "encode-mvt-demo", "--features", str(n)])

    out = {
        "features_requested": n,
        "python_bytes": len(py_bytes),
        "python_layers": {k: len(v) for k, v in py_decoded.items()},
        "rust_bytes": None if rust_bytes is None else len(rust_bytes),
        "bytes_equal": None if rust_bytes is None else rust_bytes == py_bytes,
    }
    if rust_bytes is not None:
        rust_decoded = mvt.decode(rust_bytes)
        out["rust_layers"] = {k: len(v) for k, v in rust_decoded.items()}
        out["same_layer_names"] = set(py_decoded) == set(rust_decoded)

    path = ROOT / "benchmarks/results/mvt_golden_compare_2026-12-13.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    (ROOT / "benchmarks/results/mvt_golden_python_5feat.mvt").write_bytes(py_bytes)
    if rust_bytes is not None:
        (ROOT / "benchmarks/results/mvt_golden_rust_5feat.mvt").write_bytes(rust_bytes)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
