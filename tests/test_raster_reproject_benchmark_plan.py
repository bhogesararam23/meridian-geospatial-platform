#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.reproject_benchmark_plan import (  # noqa: E402
    plan_reproject_benchmark,
)


class ReprojectBenchmarkPlanTest(unittest.TestCase):
    def test_prefers_gdal_without_evidence(self):
        plan = plan_reproject_benchmark(
            asset_id="dem1",
            candidates=[
                {"backend": "gdal", "mean_ms": 10.0, "equal_pixels": True},
                {"backend": "rust_research", "mean_ms": 5.0, "equal_pixels": True},
            ],
        )
        self.assertIsNone(plan["winner"])
        self.assertTrue(plan["prefer_gdal"])
        self.assertEqual(plan["production_backend"], "gdal")
        self.assertFalse(plan["speedups_invented"])


if __name__ == "__main__":
    unittest.main()
