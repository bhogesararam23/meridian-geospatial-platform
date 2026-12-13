#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.reverse_plan import plan_reverse_regions  # noqa: E402


class SearchReversePlanTest(unittest.TestCase):
    def test_selects_overlapping_region(self):
        regions = [
            {
                "generation_id": "de-1",
                "countries": ["DE"],
                "bbox": [5.0, 47.0, 16.0, 55.0],
            },
            {
                "generation_id": "us-1",
                "countries": ["US"],
                "bbox": [-125.0, 24.0, -66.0, 50.0],
            },
        ]
        plan = plan_reverse_regions(
            lon=10.0, lat=50.0, available_regions=regions)
        self.assertFalse(plan["executed"])
        ids = {r["generation_id"] for r in plan["selected"]}
        self.assertIn("de-1", ids)
        self.assertNotIn("us-1", ids)


if __name__ == "__main__":
    unittest.main()
