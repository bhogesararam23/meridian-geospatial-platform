#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.incremental_cross_region import (  # noqa: E402
    plan_incremental_cross_region,
)


class IncrementalCrossRegionTest(unittest.TestCase):
    def test_plan(self):
        out = plan_incremental_cross_region(
            previous_region_ids=["0/0/0", "1/0/0"],
            base_zoom=2,
            dirty_region_ids=["1/0/0"],
            west=-1.0,
            south=-1.0,
            east=1.0,
            north=1.0,
        )
        self.assertFalse(out["executed"])
        self.assertFalse(out["global_in_ram"])
        self.assertFalse(out["h3_replaced_xyz"])
        self.assertIn("query", out)
        self.assertIn("incremental_locality", out)


if __name__ == "__main__":
    unittest.main()
