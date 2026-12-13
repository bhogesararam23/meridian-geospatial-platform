#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.distributed_graph import (  # noqa: E402
    plan_distributed_graph,
)


class DistributedGraphPlanTest(unittest.TestCase):
    def test_plan_with_locality(self):
        plan = plan_distributed_graph(
            base_zoom=6,
            west=8.0, south=48.0, east=9.0, north=49.0,
            job_kinds=["graph_qc", "ch_research"],
            workers=[{"worker_id": "w1", "home_bbox": [5.0, 47.0, 16.0, 55.0]}],
            max_regions=64,
        )
        self.assertFalse(plan["executed"])
        self.assertGreaterEqual(plan["job_count"], 2)
        kinds = {j["kind"] for j in plan["jobs"]}
        self.assertIn("graph_qc", kinds)
        self.assertIn("ch_research", kinds)

    def test_plan_with_shards(self):
        plan = plan_distributed_graph(
            base_zoom=6,
            west=8.0, south=48.0, east=9.0, north=49.0,
            job_kinds=["graph_qc"],
            max_regions=64,
            max_regions_per_shard=2,
        )
        self.assertIsNotNone(plan["shards"])
        self.assertGreaterEqual(plan["shards"]["shard_count"], 1)
        self.assertTrue(any(j.get("shard_id") for j in plan["jobs"]))


if __name__ == "__main__":
    unittest.main()
