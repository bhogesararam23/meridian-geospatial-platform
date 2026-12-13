"""Python directed degree summary vs Rust graph-degrees CLI."""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _geo_bin() -> Path | None:
    env = os.environ.get("MERIDIAN_GEO_BIN")
    if env and Path(env).is_file():
        return Path(env)
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


def py_degree_stats(node_count: int, directed: list[tuple[int, int]]) -> dict:
    out_deg = [0] * node_count
    in_deg = [0] * node_count
    for u, v in directed:
        out_deg[u] += 1
        in_deg[v] += 1
    sinks = sources = isolates = through_nodes = 0
    max_out = max_in = 0
    for i in range(node_count):
        max_out = max(max_out, out_deg[i])
        max_in = max(max_in, in_deg[i])
        inn, out = in_deg[i], out_deg[i]
        if inn == 0 and out == 0:
            isolates += 1
        elif inn == 0:
            sources += 1
        elif out == 0:
            sinks += 1
        elif inn == 1 and out == 1:
            through_nodes += 1
    return {
        "nodes": node_count,
        "directed_arcs": len(directed),
        "max_out": max_out,
        "max_in": max_in,
        "sinks": sinks,
        "sources": sources,
        "isolates": isolates,
        "through_nodes": through_nodes,
    }


class GraphDegreesParityTest(unittest.TestCase):
    def test_oneway_chain_cli(self):
        bin_path = _geo_bin()
        if bin_path is None:
            self.skipTest("meridian-geo binary not built")
        # 0→1→2 Forward + isolated node 3
        node_count = 4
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
        expect = py_degree_stats(node_count, edges)
        # isolated node 3 adjusts isolates
        expect["isolates"] = 1
        with tempfile.NamedTemporaryFile(suffix=".mrgbin", delete=False) as f:
            f.write(body)
            path = f.name
        try:
            raw = subprocess.check_output(
                [str(bin_path), "graph-degrees", "--graph", path], text=True)
            rust = json.loads(raw)
        finally:
            os.unlink(path)
        for k in ("directed_arcs", "max_out", "max_in", "sinks", "sources",
                  "isolates", "through_nodes"):
            self.assertEqual(rust[k], expect[k], msg=k)


if __name__ == "__main__":
    unittest.main()
