"""Build and optionally publish a DE MRGOVL01 border overlay (local only).

Loads DE mrgbin + nodes, builds the ADR-0018 overlay document, writes a
JSON result under benchmarks/results/. With ``--publish`` also puts bytes
into a local ArchiveStore under data/artifacts (not committed).
Never invents directionality; never activates packages.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.partition import node_quadrant  # noqa: E402
from meridian.routing.partition_overlay import (  # noqa: E402
    overlay_document, overlay_sha256, publish_overlay_bytes,
)

GRAPH = ROOT / "data/artifacts/routing/graph/de_active.mrgbin"
NODES = ROOT / "data/artifacts/routing/graph/de_active.mrgbin.nodes.json"
OUT = ROOT / "benchmarks/results/de_partition_overlay_publish_2026-12-13.json"


def _load_adj(path: Path):
    data = path.read_bytes()
    if data[:8] != b"MRGBIN01":
        raise ValueError("not MRGBIN01")
    n_nodes, n_edges = struct.unpack_from("<II", data, 8)
    off = 16
    adj = [[] for _ in range(n_nodes)]
    for _ in range(n_edges):
        _eid, u, v, length = struct.unpack_from("<QIId", data, off)
        off += 24
        oneway = data[off]
        off += 4
        off += 16
        if oneway == 1:
            adj[u].append((v, length))
        elif oneway == 2:
            adj[v].append((u, length))
        else:
            adj[u].append((v, length))
            adj[v].append((u, length))
    return n_nodes, adj


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--publish", action="store_true",
                    help="put overlay into local ArchiveStore")
    args = ap.parse_args()
    if not GRAPH.is_file() or not NODES.is_file():
        print(json.dumps({"ok": False, "skipped": True,
                          "reason": "DE artifacts missing"}))
        return 0
    coords = json.loads(NODES.read_text(encoding="utf-8"))["nodes"]
    mid_lon = (min(c[0] for c in coords) + max(c[0] for c in coords)) / 2.0
    mid_lat = (min(c[1] for c in coords) + max(c[1] for c in coords)) / 2.0
    partitions = [node_quadrant(lon, lat, mid_lon, mid_lat) for lon, lat in coords]
    t0 = time.perf_counter()
    n_nodes, adj = _load_adj(GRAPH)
    load_s = time.perf_counter() - t0
    t1 = time.perf_counter()
    # Omit arcs from the on-disk summary JSON (can be large); hash full doc.
    doc = overlay_document(
        adj, partitions, mid_lon=mid_lon, mid_lat=mid_lat,
        source_graph_sha256=None,
    )
    build_s = time.perf_counter() - t1
    digest = overlay_sha256(doc)
    summary = {
        "ok": True,
        "format": doc["format"],
        "version": doc["version"],
        "nodes": n_nodes,
        "mid_lon": mid_lon,
        "mid_lat": mid_lat,
        "border_nodes": len(doc["border_nodes"]),
        "border_edge_count": doc["border_edge_count"],
        "overlay_arc_count": doc["overlay_arc_count"],
        "sha256": digest,
        "load_s": load_s,
        "build_s": build_s,
        "published": None,
        "note": "MRGOVL01 research overlay; arcs omitted from this summary file",
    }
    if args.publish:
        from meridian.archive.store import ArchiveStore
        store = ArchiveStore(ROOT / "data/artifacts")
        # Publish without embedding huge arcs twice: use full doc.
        pub = publish_overlay_bytes(store, doc)
        summary["published"] = {
            "sha256": pub["sha256"],
            "key": pub["key"],
            "bytes": pub["bytes"],
        }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
