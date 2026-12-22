#!/usr/bin/env python3
"""Dual-run MVT partition encode: production-like multi-layer fixture.

Compares Python ``mapbox_vector_tile`` (tile-engine style) against Rust
``meridian-geo encode-mvt-layers``. Structural parity after y-convention
normalization; raw bytes are not required to match.

Production path uses default ``y_coord_down=False``. An experimental
encode with ``y_coord_down=True`` is also measured for closer alignment
with Rust's native MVT y-down space
(https://github.com/mapbox/vector-tile-spec).
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTENT = 4096


def partition_fixture() -> dict:
    """Production-like layers: roads / places / water (tile-space coords)."""
    return {
        "extent": EXTENT,
        "layers": [
            {
                "name": "roads",
                "features": [
                    {
                        "id": 1,
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[100, 200], [400, 220], [700, 180]],
                        },
                        "properties": {"name": "DE-1", "class": "primary"},
                    },
                    {
                        "id": 2,
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[150, 500], [600, 520]],
                        },
                        "properties": {"name": "Local Rd", "class": "local"},
                    },
                ],
            },
            {
                "name": "places",
                "features": [
                    {
                        "id": 10,
                        "geometry": {
                            "type": "Point",
                            "coordinates": [512, 768],
                        },
                        "properties": {"name": "Dover"},
                    },
                    {
                        "id": 11,
                        "geometry": {
                            "type": "Point",
                            "coordinates": [900, 300],
                        },
                        "properties": {"name": "Wilmington"},
                    },
                ],
            },
            {
                "name": "water",
                "features": [
                    {
                        "id": 20,
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[
                                [50, 50], [250, 50], [250, 180],
                                [50, 180], [50, 50],
                            ]],
                        },
                        "properties": {"name": "pond"},
                    },
                ],
            },
        ],
    }


def _encode_python(fixture: dict, *, y_coord_down: bool) -> bytes:
    import mapbox_vector_tile as mvt

    layers = []
    for layer in fixture["layers"]:
        layers.append({
            "name": layer["name"],
            "version": 2,
            "extent": fixture["extent"],
            "features": layer["features"],
        })
    return mvt.encode(
        layers,
        default_options={"y_coord_down": y_coord_down, "extents": EXTENT},
    )


def _geo_bin() -> str | None:
    bin_path = os.environ.get("MERIDIAN_GEO_BIN")
    if bin_path:
        return bin_path
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if p.is_file():
            return str(p)
    return None


def _encode_rust(fixture: dict, bin_path: str) -> bytes:
    payload = json.dumps(fixture).encode("utf-8")
    return subprocess.check_output(
        [bin_path, "encode-mvt-layers"], input=payload)


def _layer_features(decoded_layer):
    if isinstance(decoded_layer, dict) and "features" in decoded_layer:
        return decoded_layer["features"]
    if isinstance(decoded_layer, list):
        return decoded_layer
    raise TypeError(f"unexpected layer decode type: {type(decoded_layer)}")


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


def _flip_y_coords(coords, extent=EXTENT):
    """Flip y for Point / LineString / Polygon exterior."""
    if not coords:
        return coords
    # Point: [x,y]
    if isinstance(coords[0], (int, float)):
        return [coords[0], extent - coords[1]]
    # LineString: [[x,y],...]
    if coords and isinstance(coords[0][0], (int, float)):
        return [[x, extent - y] for x, y in coords]
    # Polygon: [[[x,y],...],...]
    return [[ [x, extent - y] for x, y in ring] for ring in coords]


def _geom_equal(a, b, *, flip_b: bool) -> bool:
    ta, tb = a.get("type"), b.get("type")
    if ta != tb:
        return False
    ca, cb = a.get("coordinates"), b.get("coordinates")
    if flip_b:
        cb = _flip_y_coords(cb)
    if ta == "Point":
        return list(ca) == list(cb)
    if ta == "LineString":
        return [tuple(p) for p in ca] == [tuple(p) for p in cb]
    if ta == "Polygon":
        return _norm_ring(ca[0]) == _norm_ring(cb[0])
    return False


def _structural_compare(py_bytes: bytes, rust_bytes: bytes, *,
                        flip_rust: bool) -> dict:
    import mapbox_vector_tile as mvt

    py_d = mvt.decode(py_bytes)
    ru_d = mvt.decode(rust_bytes)
    layer_names = sorted(py_d)
    out = {
        "same_layer_names": set(py_d) == set(ru_d),
        "layer_names": layer_names,
        "layers": {},
        "structural_parity": True,
    }
    if set(py_d) != set(ru_d):
        out["structural_parity"] = False
        return out
    for name in layer_names:
        py_feats = _layer_features(py_d[name])
        ru_feats = _layer_features(ru_d[name])
        layer_ok = len(py_feats) == len(ru_feats)
        per = []
        for a, b in zip(py_feats, ru_feats, strict=False):
            same_props = a.get("properties") == b.get("properties")
            same_id = a.get("id") == b.get("id")
            same_geom = _geom_equal(
                a["geometry"], b["geometry"], flip_b=flip_rust)
            ok = same_props and same_id and same_geom
            layer_ok = layer_ok and ok
            per.append({
                "id": a.get("id"),
                "props": same_props,
                "id_match": same_id,
                "geom": same_geom,
            })
        out["layers"][name] = {
            "feature_count_match": len(py_feats) == len(ru_feats),
            "ok": layer_ok,
            "per_feature": per,
        }
        out["structural_parity"] = out["structural_parity"] and layer_ok
    return out


def main() -> int:
    fixture = partition_fixture()
    t0 = time.perf_counter()
    py_default = _encode_python(fixture, y_coord_down=False)
    py_ydown = _encode_python(fixture, y_coord_down=True)
    py_s = time.perf_counter() - t0

    bin_path = _geo_bin()
    rust_bytes = None
    rust_s = None
    if bin_path:
        t0 = time.perf_counter()
        rust_bytes = _encode_rust(fixture, bin_path)
        rust_s = time.perf_counter() - t0

    out = {
        "fixture_layers": [L["name"] for L in fixture["layers"]],
        "fixture_feature_total": sum(
            len(L["features"]) for L in fixture["layers"]),
        "python_default_bytes": len(py_default),
        "python_ydown_bytes": len(py_ydown),
        "python_encode_pair_s": round(py_s, 4),
        "rust_bytes": None if rust_bytes is None else len(rust_bytes),
        "rust_encode_s": None if rust_s is None else round(rust_s, 4),
        "bytes_equal_default_vs_rust": (
            None if rust_bytes is None else rust_bytes == py_default),
        "bytes_equal_ydown_vs_rust": (
            None if rust_bytes is None else rust_bytes == py_ydown),
        "note": (
            "Structural parity is the activation criterion; raw protobuf "
            "identity is not required for partition dual-run."
        ),
    }
    if rust_bytes is not None:
        out["vs_default_flip_rust"] = _structural_compare(
            py_default, rust_bytes, flip_rust=True)
        out["vs_ydown_no_flip"] = _structural_compare(
            py_ydown, rust_bytes, flip_rust=False)

    results = ROOT / "benchmarks/results"
    results.mkdir(parents=True, exist_ok=True)
    path = results / "mvt_partition_dual_run_2026-12-13.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    (results / "mvt_partition_python_default.mvt").write_bytes(py_default)
    (results / "mvt_partition_python_ydown.mvt").write_bytes(py_ydown)
    if rust_bytes is not None:
        (results / "mvt_partition_rust.mvt").write_bytes(rust_bytes)
    print(json.dumps(out, indent=2))
    if rust_bytes is None:
        return 0
    ok = (
        out["vs_default_flip_rust"]["structural_parity"]
        or out["vs_ydown_no_flip"]["structural_parity"]
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
