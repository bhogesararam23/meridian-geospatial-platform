"""Geographic quadrant partition report."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.partition import (  # noqa: E402
    compare_full_vs_stitched,
    node_quadrant,
    partition_report,
    stitched_cost,
    split_adjacency,
    build_border_overlay,
)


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

    def test_stitch_matches_full_on_chain(self):
        # Line 0-1-2-3 with mid cut between 1 and 2 (partitions 0,0,1,1).
        adj = [
            [(1, 10.0)],
            [(0, 10.0), (2, 5.0)],
            [(1, 5.0), (3, 7.0)],
            [(2, 7.0)],
        ]
        partitions = [0, 0, 1, 1]
        rep = compare_full_vs_stitched(adj, partitions, [(0, 3), (1, 2), (0, 1)])
        self.assertEqual(rep["equal"], 3)
        self.assertEqual(rep["stitched_worse"], 0)
        self.assertEqual(rep["stitched_better"], 0)
        internal, border, bnodes = split_adjacency(adj, partitions)
        overlay = build_border_overlay(internal, partitions, bnodes, border)
        self.assertAlmostEqual(
            stitched_cost(0, 3, partitions, internal, overlay, bnodes), 22.0,
        )


if __name__ == "__main__":
    unittest.main()
