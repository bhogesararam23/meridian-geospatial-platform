#!/usr/bin/env python3
"""Repeatable GEO-0015 benchmark harness (Workstream K).

Measures offline CPU time, throughput, and peak Python heap (tracemalloc) for:
  1. GeoJSON extraction (1,000-feature synthetic regional fixture — NOT production claims)
  2. 6-tier Entity Resolution classification (10,000 candidate scorings)
  3. Independent search evaluation harness (fixtures/eval/independent_places_v1.json)
  4. .mrregion package verification + safe extraction (512 KiB archive)

Emits JSON with pinned Python/OS/CPU environment metadata.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
import tempfile
import time
import tracemalloc
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.extract.adapters import extract_geojson  # noqa: E402
from meridian.match.engine import classify_match_tier  # noqa: E402
from meridian.region.package import (  # noqa: E402
    MANIFEST_NAME,
    extract_package_safe,
    verify_package,
)
from meridian.search.independent_eval import evaluate_search  # noqa: E402


def _measure(fn):
    tracemalloc.start()
    t0 = time.perf_counter()
    res = fn()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "elapsed_ms": round(elapsed_ms, 2),
        "peak_heap_kib": round(peak_bytes / 1024.0, 1),
        "result": res,
    }


def main() -> int:
    # 1. GeoJSON extraction (1,000 features)
    fc_text = json.dumps({
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": f"F-{i}",
                "properties": {"name": f"Place {i}", "country_code": "NL"},
                "geometry": {"type": "Point", "coordinates": [4.5 + (i % 100) * 0.01, 51.5 + (i // 100) * 0.01]},
            }
            for i in range(1000)
        ],
    })
    b_extract = _measure(lambda: len(extract_geojson(fc_text)[0]))

    # 2. 6-tier ER classification (10,000 pairs)
    def _run_er():
        counts = {}
        for i in range(10_000):
            s = (i % 100) / 100.0
            t = classify_match_tier(
                s,
                {"external_id": 1.0 if i % 10 == 0 else None, "name": s, "feature_class": 1.0, "geometry": s},
            )["tier"]
            counts[t] = counts.get(t, 0) + 1
        return counts

    b_er = _measure(_run_er)

    # 3. Independent evaluation harness
    b_eval = _measure(lambda: evaluate_search(lambda q, cc: [])["positives"])

    # 4. .mrregion verify + safe extract (512 KiB)
    payload = os.urandom(512 * 1024)
    sha = hashlib.sha256(payload).hexdigest()
    manifest = {
        "schema_version": "1.0",
        "contents": [{
            "kind": "vector_tiles",
            "id": "bench-tiles",
            "arcname": "vector/bench.pmtiles",
            "sha256": sha,
            "size_bytes": len(payload),
        }],
    }
    with tempfile.TemporaryDirectory() as td:
        pkg = Path(td) / "bench.mrregion"
        with zipfile.ZipFile(pkg, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("vector/bench.pmtiles", payload)
            zf.writestr(MANIFEST_NAME, json.dumps(manifest))
        b_pkg = _measure(lambda: (
            verify_package(pkg)["ok"],
            extract_package_safe(pkg, Path(td) / "out")["total_bytes"],
        ))

    report = {
        "benchmark": "bench_geo0015",
        "note": "Single-workstation offline micro-benchmark; not planet-scale production claims.",
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
        },
        "extract_1000_geojson": b_extract,
        "er_classify_10000_pairs": b_er,
        "independent_eval_harness": b_eval,
        "mrregion_verify_and_extract_512kib": b_pkg,
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
