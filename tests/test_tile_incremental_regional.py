#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.incremental_regional import (  # noqa: E402
    plan_incremental_regional,
)


class IncrementalRegionalTest(unittest.TestCase):
    def test_no_activation(self):
        plan = plan_incremental_regional(
            release_id="r1",
            region_id="eu",
            base_zoom=8,
            min_zoom=8,
            max_zoom=8,
            west=8.0,
            south=47.0,
            east=9.0,
            north=48.0,
            previous_region_ids=["8/134/87"],
            dirty_region_ids=["8/134/87"],
            digests=["abc"],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["activated"])
        self.assertFalse(plan["digests_invented"])
        self.assertTrue(plan["encode_sequential"])


if __name__ == "__main__":
    unittest.main()
