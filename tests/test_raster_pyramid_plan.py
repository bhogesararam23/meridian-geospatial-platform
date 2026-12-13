#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.pyramid_plan import (  # noqa: E402
    plan_pyramid_jobs,
    plan_pyramid_levels,
)


class RasterPyramidPlanTest(unittest.TestCase):
    def test_levels_and_jobs(self):
        levels = plan_pyramid_levels(
            asset_id="dem1", width=4096, height=2048, min_size=256)
        self.assertFalse(levels["built"])
        self.assertGreater(levels["level_count"], 2)
        jobs = plan_pyramid_jobs(
            asset_id="dem1", width=4096, height=2048, resampling="average")
        self.assertGreaterEqual(jobs["job_count"], 1)
        self.assertEqual(jobs["jobs"][0]["kind"], "pyramid_overview")


if __name__ == "__main__":
    unittest.main()
