#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.query_plan import plan_search_regions  # noqa: E402


class SearchQueryPlanTest(unittest.TestCase):
    def test_country_and_bbox_filters(self):
        regions = [
            {"generation_id": "de", "scope": "regional",
             "countries": ["DE"], "bbox": [5.0, 47.0, 16.0, 55.0]},
            {"generation_id": "fr", "scope": "regional",
             "countries": ["FR"], "bbox": [-5.0, 41.0, 10.0, 51.0]},
            {"generation_id": "global", "scope": "global", "countries": []},
            {"generation_id": "", "countries": ["US"]},
        ]
        plan = plan_search_regions(
            available_regions=regions,
            countries=["DE"],
            bbox=[8.0, 48.0, 9.0, 49.0],
            max_regions=8,
        )
        ids = [r["generation_id"] for r in plan["selected"]]
        self.assertIn("de", ids)
        self.assertIn("global", ids)
        self.assertNotIn("fr", ids)
        self.assertFalse(plan["truncated"])

    def test_truncation(self):
        regions = [
            {"generation_id": f"r{i}", "scope": "global"}
            for i in range(5)
        ]
        plan = plan_search_regions(
            available_regions=regions, max_regions=2)
        self.assertEqual(plan["selected_count"], 2)
        self.assertTrue(plan["truncated"])


if __name__ == "__main__":
    unittest.main()
