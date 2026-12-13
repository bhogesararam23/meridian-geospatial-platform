#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.incremental_locality import (  # noqa: E402
    plan_incremental_locality,
)


class IncrementalLocalityTest(unittest.TestCase):
    def test_composes_without_inventing_dirt(self):
        plan = plan_incremental_locality(
            previous_region_ids=["r1", "r2", "r3"],
            dirty_region_ids=["r2"],
            region_digests={"r2": ["abc"]},
            workers=[{"worker_id": "w1", "region_ids": ["r2"]}],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["dirty_invented"])
        self.assertFalse(plan["blobs_copied"])
        self.assertIsNotNone(plan["locality"])


if __name__ == "__main__":
    unittest.main()
