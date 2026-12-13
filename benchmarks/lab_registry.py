"""Unified performance research lab registry (machine-readable index).

Lists existing subsystem benches and expected result artifact patterns.
Does not invent timings — only catalogues what can be run and where
results land. Exit 0 prints JSON; ``--check`` verifies listed scripts exist.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = Path(__file__).resolve().parent
RESULTS = BENCH / "results"

# Subsystem → script relative to repo root, result glob under benchmarks/results
ENTRIES = [
    {
        "id": "haversine_py_vs_rust",
        "subsystem": "spatial",
        "script": "benchmarks/haversine_vs_vincenty.py",
        "metrics": ["rps", "wall_s"],
        "results_glob": "haversine_*_2026-*.json",
    },
    {
        "id": "dijkstra_grid",
        "subsystem": "routing",
        "script": "benchmarks/rust_router_vs_offline_de.py",
        "metrics": ["mean_s", "delta_m"],
        "results_glob": "rust_router_vs_offline_de_*.json",
    },
    {
        "id": "mrgbin_server",
        "subsystem": "routing",
        "script": "benchmarks/mrgbin_server_bench.py",
        "metrics": ["rps", "mean_s", "cold_s", "warm_s"],
        "results_glob": "mrgbin_server_bench_*.json",
    },
    {
        "id": "edge_route_parity_de",
        "subsystem": "routing",
        "script": "benchmarks/edge_route_parity_de.py",
        "metrics": ["delta_m", "pairs"],
        "results_glob": "edge_route_parity_de_*.json",
    },
    {
        "id": "ratelimit_reserve",
        "subsystem": "gateway",
        "script": "benchmarks/ratelimit_reserve_workers.py",
        "metrics": ["allowed", "denied", "db_count"],
        "results_glob": "ratelimit_reserve_workers_*.json",
    },
    {
        "id": "filter_radius_prefilter",
        "subsystem": "spatial",
        "script": "benchmarks/filter_radius_prefilter.py",
        "metrics": ["speedup", "wall_s"],
        "results_glob": "filter_radius_prefilter_*.json",
    },
    {
        "id": "ndvi_py_vs_rust",
        "subsystem": "raster",
        "script": "benchmarks/ndvi_py_vs_rust.py",
        "metrics": ["mpix_s"],
        "results_glob": "ndvi_py_vs_rust_*.json",
    },
    {
        "id": "simplify_rdp",
        "subsystem": "tiles",
        "script": "benchmarks/simplify_rdp_py_vs_rust.py",
        "metrics": ["speedup", "out_len"],
        "results_glob": "simplify_rdp_py_vs_rust_*.json",
    },
    {
        "id": "mvt_encode_baseline",
        "subsystem": "tiles",
        "script": "benchmarks/mvt_encode_baseline.py",
        "metrics": ["encodes_s", "mean_bytes"],
        "results_glob": "mvt_encode_python_baseline_*.json",
    },
    {
        "id": "pmtiles_range_smoke",
        "subsystem": "tiles",
        "script": "benchmarks/pmtiles_range_smoke.py",
        "metrics": ["status"],
        "results_glob": "pmtiles_range_*.json",
    },
    {
        "id": "graph_connectivity",
        "subsystem": "graph",
        "script": "benchmarks/graph_connectivity_parity.py",
        "metrics": ["components", "largest_ppm"],
        "results_glob": "de_graph_connectivity_*.json",
    },
    {
        "id": "alt_vs_dijkstra_grid",
        "subsystem": "routing",
        "script": "benchmarks/alt_vs_dijkstra_grid.py",
        "metrics": ["python_dijkstra_s", "python_cost"],
        "results_glob": "alt_vs_dijkstra_grid_*.json",
    },
    {
        "id": "renderer_decode",
        "subsystem": "renderer",
        "script": "renderer/bench/decode_bench.mjs",
        "metrics": ["mean_ms", "features"],
        "results_glob": "renderer_decode_bench_*.json",
    },
    {
        "id": "de_quadrant_partition",
        "subsystem": "graph",
        "script": "benchmarks/de_quadrant_partition.py",
        "metrics": ["border_fraction", "edges_border", "quadrant_node_counts"],
        "results_glob": "de_quadrant_partition_*.json",
    },
]


def registry_doc() -> dict:
    return {
        "ok": True,
        "lab": "meridian-performance-research",
        "results_dir": str(RESULTS.relative_to(ROOT)).replace("\\", "/"),
        "note": "Timings must come from executed benches; never fabricate.",
        "entries": ENTRIES,
        "entry_count": len(ENTRIES),
    }


def check_scripts() -> dict:
    missing = []
    present = []
    for e in ENTRIES:
        p = ROOT / e["script"]
        if p.is_file():
            present.append(e["id"])
        else:
            missing.append(e["script"])
    return {
        "ok": not missing,
        "present_count": len(present),
        "missing": missing,
        "present": present,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="verify listed scripts exist on disk")
    ap.add_argument("--subsystem", default=None,
                    help="filter entries by subsystem id")
    args = ap.parse_args(argv)
    doc = registry_doc()
    if args.subsystem:
        doc["entries"] = [
            e for e in doc["entries"] if e["subsystem"] == args.subsystem
        ]
        doc["entry_count"] = len(doc["entries"])
    if args.check:
        c = check_scripts()
        doc["check"] = c
        print(json.dumps(doc, indent=2, sort_keys=True))
        return 0 if c["ok"] else 1
    print(json.dumps(doc, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
