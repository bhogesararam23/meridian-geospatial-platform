"""Geographic quadrant partition report."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.partition import node_quadrant, partition_report  # noqa: E402


class GraphPartitionTest(unittest.TestCase):
    def test_quadrants(self):
        self.assertEqual(node_quadrant(-1, -1, 0, 0), 0)
        self.assertEqual(node_quadrant(1, -1, 0, 0), 1)
        self.assertEqual(node_quadrant(-1, 1, 0, 0), 2)
        self.assertEqual(node_quadrant(1, 1, 0, 0), 3)

    def test_border_edge(self):
        nodes = [
            {"node_id": 0, "lon": -1, "lat": -1},
            {"node_id": 1, "lon": 1, "lat": -1},
            {"node_id": 2, "lon": -1, "lat": 1},
        ]
        edges = [
            {"from_node": 0, "to_node": 1},  # border SE-SW
            {"from_node": 0, "to_node": 2},  # border SW-NW
            {"from_node": 0, "to_node": 0},  # same node weird — internal
        ]
        # Fix: 0->0 is same partition internal
        edges[2] = {"from_node": 1, "to_node": 1}
        rep = partition_report(nodes, edges, mid_lon=0, mid_lat=0)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["edges_border"], 2)
        self.assertGreater(rep["border_fraction"], 0)


if __name__ == "__main__":
    unittest.main()
