#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.graph_partition import plan_graph_partitions  # noqa: E402


class GraphPartitionTest(unittest.TestCase):
    def test_oversized_flag(self):
        plan = plan_graph_partitions(
            graph_id="g1",
            partitions=[
                {"partition_id": "p1", "node_count": 100},
                {"partition_id": "p2", "node_count": 5000},
            ],
            max_nodes_per_partition=1000,
        )
        self.assertFalse(plan["cuts_invented"])
        self.assertFalse(plan["production_wired"])
        self.assertEqual(plan["oversized_count"], 1)


if __name__ == "__main__":
    unittest.main()
