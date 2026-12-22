#!/usr/bin/env python3
"""Cross-language parity: Python ch_research vs Rust meridian-geo ch-parity."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import ch_research as CH  # noqa: E402


def _geo_bin() -> Path | None:
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


class ChNativeParityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.geo = _geo_bin()

    def test_path_graph_matches_python(self):
        if self.geo is None:
            self.skipTest("meridian-geo binary not built")
        adj = [
            [(1, 1.0)],
            [(0, 1.0), (2, 1.0)],
            [(1, 1.0), (3, 1.0)],
            [(2, 1.0)],
        ]
        pairs = [(0, 3), (0, 2), (1, 3), (3, 0)]
        order = [1, 2, 0, 3]
        py = CH.parity_report(adj, pairs, order=order)
        payload = {
            "adj": [[[v, w] for v, w in row] for row in adj],
            "pairs": [list(p) for p in pairs],
            "order": order,
        }
        out = subprocess.check_output(
            [str(self.geo), "ch-parity"],
            input=json.dumps(payload),
            text=True,
        )
        rs = json.loads(out)
        self.assertEqual(rs["equal"], py["equal"])
        self.assertEqual(rs["incomplete_ch"], py["incomplete_ch"])
        self.assertEqual(rs["order"], py["order"])
        for a, b in zip(py["rows"], rs["rows"], strict=False):
            self.assertEqual(a["equal"], b["equal"])
            self.assertAlmostEqual(
                float(a["dijkstra"]), float(b["dijkstra"]), places=9)
            self.assertAlmostEqual(
                float(a["ch_up_down"]), float(b["ch_up_down"]), places=9)

    def test_triangle_auto_order_matches(self):
        if self.geo is None:
            self.skipTest("meridian-geo binary not built")
        adj = [
            [(1, 1.0), (2, 1.5)],
            [(0, 1.0), (2, 1.0)],
            [(0, 1.5), (1, 1.0)],
        ]
        pairs = [(0, 2), (1, 0), (2, 1)]
        py = CH.parity_report(adj, pairs)
        payload = {
            "adj": [[[v, w] for v, w in row] for row in adj],
            "pairs": [list(p) for p in pairs],
        }
        out = subprocess.check_output(
            [str(self.geo), "ch-parity"],
            input=json.dumps(payload),
            text=True,
        )
        rs = json.loads(out)
        self.assertEqual(rs["equal"], 3)
        self.assertEqual(rs["equal"], py["equal"])
        self.assertEqual(rs["order"], py["order"])


if __name__ == "__main__":
    unittest.main()
