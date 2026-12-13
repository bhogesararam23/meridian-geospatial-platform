#!/usr/bin/env python3
"""Parity: Python union-find vs Rust graph-connectivity on a tiny graph."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _geo_bin() -> str | None:
    p = os.environ.get("MERIDIAN_GEO_BIN")
    if p:
        return p
    for cand in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if cand.is_file():
            return str(cand)
    return None


def py_scc(node_count: int, directed_edges: list[tuple[int, int]]) -> dict:
    """Tarjan SCC sizes (parity with Rust strongly_connected_components)."""
    adj: list[list[int]] = [[] for _ in range(node_count)]
    for u, v in directed_edges:
        adj[u].append(v)

    index = 0
    stack: list[int] = []
    on_stack = [False] * node_count
    indices = [-1] * node_count
    lowlink = [0] * node_count
    sizes: list[int] = []

    def strongconnect(v: int) -> None:
        nonlocal index
        indices[v] = index
        lowlink[v] = index
        index += 1
        stack.append(v)
        on_stack[v] = True
        for w in adj[v]:
            if indices[w] < 0:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif on_stack[w]:
                lowlink[v] = min(lowlink[v], indices[w])
        if lowlink[v] == indices[v]:
            size = 0
            while True:
                w = stack.pop()
                on_stack[w] = False
                size += 1
                if w == v:
                    break
            sizes.append(size)

    for v in range(node_count):
        if indices[v] < 0:
            strongconnect(v)
    top = sorted(sizes, reverse=True)
    largest = top[0] if top else 0
    return {
        "components": len(top),
        "largest_nodes": largest,
        "isolated_nodes": sum(1 for s in top if s == 1),
        "top_sizes": top[:16],
    }


def py_components(node_count: int, edges: list[tuple[int, int]]) -> dict:
    parent = list(range(node_count))
    rank = [0] * node_count

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def unite(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra == rb:
            return
        if rank[ra] < rank[rb]:
            ra, rb = rb, ra
        parent[rb] = ra
        if rank[ra] == rank[rb]:
            rank[ra] += 1

    for u, v in edges:
        unite(u, v)
    sizes: dict[int, int] = {}
    for i in range(node_count):
        r = find(i)
        sizes[r] = sizes.get(r, 0) + 1
    top = sorted(sizes.values(), reverse=True)
    largest = top[0] if top else 0
    return {
        "components": len(top),
        "largest_nodes": largest,
        "isolated_nodes": sum(1 for s in top if s == 1),
        "top_sizes": top[:16],
    }


def write_tiny_and_compare() -> int:
    import struct

    bin_path = _geo_bin()
    if not bin_path:
        print(json.dumps({"skipped": True}))
        return 0

    # Two islands: 0-1 and 2-3 plus isolated node 4
    edges = [(0, 1), (2, 3)]
    node_count = 5
    edge_recs = []
    for i, (u, v) in enumerate(edges):
        # id u64, from u32, to u32, length f64, oneway u8, pad3, class8, maxspeed f64
        rec = struct.pack("<QIId", i + 1, u, v, 10.0)
        rec += struct.pack("<B", 0)
        rec += b"\x00\x00\x00"
        rec += b"S1400\x00\x00\x00"
        rec += struct.pack("<d", float("nan"))
        edge_recs.append(rec)
    body = b"MRGBIN01" + struct.pack("<II", node_count, len(edges)) + b"".join(edge_recs)

    py = py_components(node_count, edges)
    with tempfile.NamedTemporaryFile(suffix=".mrgbin", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        raw = subprocess.check_output(
            [bin_path, "graph-connectivity", "--graph", path], text=True)
        rust = json.loads(raw)
    finally:
        os.unlink(path)

    out = {
        "python": py,
        "rust": {
            "components": rust["components"],
            "largest_nodes": rust["largest_nodes"],
            "isolated_nodes": rust["isolated_nodes"],
            "top_sizes": rust["top_sizes"],
        },
        "match": (
            py["components"] == rust["components"]
            and py["largest_nodes"] == rust["largest_nodes"]
            and py["isolated_nodes"] == rust["isolated_nodes"]
            and py["top_sizes"] == rust["top_sizes"]
        ),
    }
    dest = ROOT / "benchmarks/results/graph_connectivity_parity_2026-12-13.json"
    dest.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0 if out["match"] else 1


def write_tiny_scc_and_compare() -> int:
    """Oneway chain 0→1→2: undirected=1 component, SCC=3 singletons."""
    import struct

    bin_path = _geo_bin()
    if not bin_path:
        print(json.dumps({"skipped": True, "mode": "scc"}))
        return 0

    # oneway u8: 1 = Forward
    node_count = 3
    edges = [(0, 1), (1, 2)]
    edge_recs = []
    for i, (u, v) in enumerate(edges):
        rec = struct.pack("<QIId", i + 1, u, v, 10.0)
        rec += struct.pack("<B", 1)  # Forward
        rec += b"\x00\x00\x00"
        rec += b"S1400\x00\x00\x00"
        rec += struct.pack("<d", float("nan"))
        edge_recs.append(rec)
    body = b"MRGBIN01" + struct.pack("<II", node_count, len(edges)) + b"".join(edge_recs)
    py = py_scc(node_count, edges)
    with tempfile.NamedTemporaryFile(suffix=".mrgbin", delete=False) as f:
        f.write(body)
        path = f.name
    try:
        raw = subprocess.check_output(
            [bin_path, "graph-connectivity", "--graph", path, "--directed"],
            text=True)
        rust = json.loads(raw)
    finally:
        os.unlink(path)

    out = {
        "mode": "scc",
        "python": py,
        "rust": {
            "mode": rust.get("mode"),
            "components": rust["components"],
            "largest_nodes": rust["largest_nodes"],
            "isolated_nodes": rust["isolated_nodes"],
            "top_sizes": rust["top_sizes"],
        },
        "match": (
            rust.get("mode") == "scc"
            and py["components"] == rust["components"]
            and py["largest_nodes"] == rust["largest_nodes"]
            and py["isolated_nodes"] == rust["isolated_nodes"]
            and py["top_sizes"] == rust["top_sizes"]
        ),
    }
    dest = ROOT / "benchmarks/results/graph_scc_parity_2026-12-13.json"
    dest.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0 if out["match"] else 1


if __name__ == "__main__":
    rc = write_tiny_and_compare()
    if rc != 0:
        raise SystemExit(rc)
    raise SystemExit(write_tiny_scc_and_compare())
