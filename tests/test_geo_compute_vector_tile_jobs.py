#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.vector_tile_jobs import (  # noqa: E402
    plan_distributed_vector_tiles,
)


class VectorTileJobsTest(unittest.TestCase):
    def test_shard_jobs(self):
        plan = plan_distributed_vector_tiles(
            base_zoom=6,
            west=8.0, south=48.0, east=9.0, north=49.0,
            max_regions_per_shard=2,
            max_regions=64,
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["activatable"])
        self.assertTrue(plan["jobs"][0]["production_sequential"])
        self.assertGreaterEqual(plan["job_count"], 1)


if __name__ == "__main__":
    unittest.main()
