#!/usr/bin/env python3
"""Compare Python vs Rust demo MVT encodes (structural decode).

Findings (2026-12-13):
- Earlier ``len(layer)==4`` was a false alarm: decode returns a FeatureCollection
  dict (extent/version/features/type), not a feature list.
- Both encoders emit 5 features for ``--features 5``.
- Raw protobuf bytes differ (Python ~176 B with ids, Rust ~184 B).
- Rings match after applying MVT y-down flip (``y' = extent - y``) to Rust
  coordinates and normalizing winding order.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTENT = 4096


def _features(n=5):
    feats = []
    for i in range(n):
        x0, y0 = i * 100, i * 50
        ring = [[x0, y0], [x0 + 40, y0], [x0 + 40, y0 + 40],
                [x0, y0 + 40], [x0, y0]]
        feats.append({
            "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {"name": f"f{i}"},
            "id": i,
        })
    return feats


def _norm_ring(ring):
    pts = [tuple(p) for p in (ring[:-1] if ring and ring[0] == ring[-1] else ring)]
    if not pts:
        return []
    i = min(range(len(pts)), key=lambda k: pts[k])
    pts = pts[i:] + pts[:i]
    area = sum(
        pts[j][0] * pts[(j + 1) % len(pts)][1]
        - pts[(j + 1) % len(pts)][0] * pts[j][1]
        for j in range(len(pts)))
    if area < 0:
        pts = list(reversed(pts))
        i = min(range(len(pts)), key=lambda k: pts[k])
        pts = pts[i:] + pts[:i]
    return pts


def _flip_y(ring, extent=EXTENT):
    return [[x, extent - y] for x, y in ring]


def _layer_features(decoded_layer):
    if isinstance(decoded_layer, dict) and "features" in decoded_layer:
        return decoded_layer["features"]
    if isinstance(decoded_layer, list):
        return decoded_layer
    raise TypeError(f"unexpected layer decode type: {type(decoded_layer)}")


def main() -> int:
    import mapbox_vector_tile as mvt

    n = 5
    layers = [{"name": "places", "version": 2, "extent": EXTENT,
               "features": _features(n)}]
    py_bytes = mvt.encode(layers)
    py_decoded = mvt.decode(py_bytes)
    py_feats = _layer_features(py_decoded["places"])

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
        "python_feature_count": len(py_feats),
        "rust_bytes": None if rust_bytes is None else len(rust_bytes),
        "bytes_equal": None if rust_bytes is None else rust_bytes == py_bytes,
        "note": "len(layer_dict)==4 was FeatureCollection keys, not feature count",
    }
    if rust_bytes is not None:
        rust_decoded = mvt.decode(rust_bytes)
        rust_feats = _layer_features(rust_decoded["places"])
        out["rust_feature_count"] = len(rust_feats)
        out["same_layer_names"] = set(py_decoded) == set(rust_decoded)
        out["feature_count_match"] = len(py_feats) == len(rust_feats) == n
        props_ok = ids_ok = rings_ok = True
        per = []
        for a, b in zip(py_feats, rust_feats, strict=False):
            same_props = a.get("properties") == b.get("properties")
            same_id = a.get("id") == b.get("id")
            na = _norm_ring(a["geometry"]["coordinates"][0])
            nb = _norm_ring(_flip_y(b["geometry"]["coordinates"][0]))
            same_ring = na == nb
            props_ok = props_ok and same_props
            ids_ok = ids_ok and same_id
            rings_ok = rings_ok and same_ring
            per.append({
                "name": (a.get("properties") or {}).get("name"),
                "props": same_props, "id": same_id, "ring_yflip": same_ring,
            })
        out["properties_match"] = props_ok
        out["ids_match"] = ids_ok
        out["rings_match_after_y_flip"] = rings_ok
        out["structural_parity"] = (
            out["feature_count_match"] and props_ok and ids_ok and rings_ok)
        out["per_feature"] = per
        out["y_convention"] = (
            "Rust mvt 0.10 encodes y-down tile space; Python mapbox_vector_tile "
            "default decode is y-up. Flip y'=extent-y before comparing rings.")

    path = ROOT / "benchmarks/results/mvt_golden_compare_2026-12-13.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    (ROOT / "benchmarks/results/mvt_golden_python_5feat.mvt").write_bytes(py_bytes)
    if rust_bytes is not None:
        (ROOT / "benchmarks/results/mvt_golden_rust_5feat.mvt").write_bytes(rust_bytes)
    print(json.dumps(out, indent=2))
    return 0 if rust_bytes is None or out.get("structural_parity") else 1


if __name__ == "__main__":
    raise SystemExit(main())
