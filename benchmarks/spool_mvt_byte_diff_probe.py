#!/usr/bin/env python3
"""Diagnose MVT byte divergence after TileSpool NDJSON round-trip.

Does **not** activate any tileset. Produces structural + byte diagnostics
for the known spool vs direct-encode gap (see tile_spool_candidate.json).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _encode(features: list[dict]) -> bytes:
    import mapbox_vector_tile as mvt
    from meridian.tile.engine import _canonical_mvt_feature

    layers: dict[str, list] = {}
    order = []
    for f in features:
        cls = f.get("_layer") or "feature"
        if cls not in layers:
            layers[cls] = []
            order.append(cls)
        layers[cls].append(_canonical_mvt_feature(f))
    return mvt.encode([
        {"name": name, "version": 2, "extent": 4096, "features": layers[name]}
        for name in order
    ])


def _fixture() -> list[dict]:
    return [
        {
            "id": 1,
            "_layer": "places",
            "geometry": {
                "type": "Point",
                "coordinates": [100.5, 200.25],
            },
            "properties": {"name": "A"},
        },
        {
            "id": 2,
            "_layer": "roads",
            "geometry": {
                "type": "LineString",
                "coordinates": [[0.0, 0.0], [10.125, 20.5], [30.0, 40.0]],
            },
            "properties": {"name": "R1", "class": "local"},
        },
        {
            "id": 3,
            "_layer": "water",
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [1.0, 1.0], [5.0, 1.0], [5.0, 4.0], [1.0, 4.0], [1.0, 1.0],
                ]],
            },
            "properties": {"name": "pond"},
        },
    ]


def main() -> int:
    import mapbox_vector_tile as mvt
    from meridian.tile.spool import TileSpool

    feats = _fixture()
    direct = _encode(feats)

    spool = TileSpool(max_open=8)
    try:
        for f in feats:
            # All features in one tile for this probe
            spool.add(0, 0, 0, f)
        roundtrip_feats = None
        for _key, loaded in spool.tiles():
            roundtrip_feats = loaded
            break
    finally:
        spool.cleanup()

    assert roundtrip_feats is not None
    via_spool = _encode(roundtrip_feats)

    # JSON identity of feature payload (minus encoding)
    def canon(fs):
        return json.dumps(
            [{k: v for k, v in f.items()} for f in fs],
            sort_keys=True, separators=(",", ":"), default=str)

    out = {
        "direct_bytes": len(direct),
        "spool_bytes": len(via_spool),
        "bytes_equal": direct == via_spool,
        "json_features_equal": canon(feats) == canon(roundtrip_feats),
        "decoded_equal": mvt.decode(direct) == mvt.decode(via_spool),
        "first_diff_offset": None,
        "note": (
            "If decoded_equal and not bytes_equal, activation gate should "
            "remain structural (as with Rust MVT dual-run). If json differs, "
            "NDJSON float/type coercion is the root cause."
        ),
        "activation": "not performed",
    }
    if direct != via_spool:
        n = min(len(direct), len(via_spool))
        for i in range(n):
            if direct[i] != via_spool[i]:
                out["first_diff_offset"] = i
                out["direct_slice"] = list(direct[max(0, i - 2): i + 6])
                out["spool_slice"] = list(via_spool[max(0, i - 2): i + 6])
                break
        else:
            out["first_diff_offset"] = "length"

    path = ROOT / "benchmarks/results/spool_mvt_byte_diff_probe_2026-12-13.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
