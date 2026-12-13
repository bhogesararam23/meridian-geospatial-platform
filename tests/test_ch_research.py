#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import ch_research as CH  # noqa: E402


class ChResearchTest(unittest.TestCase):
    def test_path_graph_parity_with_witnesses(self):
        adj = [
            [(1, 1.0)],
            [(0, 1.0), (2, 1.0)],
            [(1, 1.0), (3, 1.0)],
            [(2, 1.0)],
        ]
        pairs = [(0, 3), (0, 2), (1, 3), (3, 0)]
        rep = CH.parity_report(adj, pairs, order=[1, 2, 0, 3])
        self.assertEqual(rep["incomplete_ch"], 0)
        self.assertEqual(rep["equal"], len(pairs))
        for row in rep["rows"]:
            self.assertTrue(row["equal"], row)

    def test_triangle_parity(self):
        adj = [
            [(1, 1.0), (2, 1.5)],
            [(0, 1.0), (2, 1.0)],
            [(0, 1.5), (1, 1.0)],
        ]
        rep = CH.parity_report(adj, [(0, 2), (1, 0), (2, 1)])
        self.assertEqual(rep["equal"], 3)


if __name__ == "__main__":
    unittest.main()
