#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.distributed_tile_locality import (  # noqa: E402
    plan_distributed_tile_locality,
)


class DistributedTileLocalityTest(unittest.TestCase):
    def test_plan(self):
        out = plan_distributed_tile_locality(
            base_zoom=2,
            west=-1.0,
            south=-1.0,
            east=1.0,
            north=1.0,
            region_digests={"2/1/1": ["aabb"]},
            workers=[{
                "worker_id": "w1",
                "home_regions": ["2/1/1"],
            }],
        )
        self.assertFalse(out["executed"])
        self.assertFalse(out["activated"])
        self.assertFalse(out["digests_invented"])
        self.assertFalse(out["blobs_copied"])


if __name__ == "__main__":
    unittest.main()
