"""Measure DE mrgbin geographic quadrant border fraction (local artifact).

Requires ``data/artifacts/routing/graph/de_active.mrgbin`` (+ ``.nodes.json``).
Does not commit the binary. Writes benchmarks/results JSON.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.partition import partition_report  # noqa: E402

GRAPH = ROOT / "data/artifacts/routing/graph/de_active.mrgbin"
NODES = ROOT / "data/artifacts/routing/graph/de_active.mrgbin.nodes.json"
OUT = ROOT / "benchmarks/results/de_quadrant_partition_2026-12-13.json"


def _edges_from_mrgbin(path: Path) -> list[dict]:
    data = path.read_bytes()
    if data[:8] != b"MRGBIN01":
        raise ValueError("not MRGBIN01")
    _n_nodes, n_edges = struct.unpack_from("<II", data, 8)
    off = 16
    edges = []
    for _ in range(n_edges):
        _eid, u, v, _length = struct.unpack_from("<QIId", data, off)
        off += 8 + 4 + 4 + 8
        off += 1  # oneway
        off += 3  # pad
        off += 8  # road_class
        off += 8  # maxspeed
        edges.append({"from_node": u, "to_node": v})
    return edges


def main() -> int:
    if not GRAPH.is_file() or not NODES.is_file():
        print(json.dumps({"ok": False, "skipped": True,
                          "reason": "DE mrgbin/nodes not present locally"}))
        return 0
    coords = json.loads(NODES.read_text(encoding="utf-8"))["nodes"]
    nodes = [{"node_id": i, "lon": c[0], "lat": c[1]}
             for i, c in enumerate(coords)]
    edges = _edges_from_mrgbin(GRAPH)
    rep = partition_report(nodes, edges)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(json.dumps({"wrote": str(OUT), **{
        k: rep[k] for k in (
            "ok", "node_count", "edges_border", "edges_internal",
            "border_fraction", "quadrant_node_counts", "mid_lon", "mid_lat",
        ) if k in rep
    }}, indent=2, sort_keys=True))
    return 0 if rep.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
