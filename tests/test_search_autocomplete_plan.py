#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.autocomplete_plan import plan_autocomplete_regions  # noqa: E402


class AutocompletePlanTest(unittest.TestCase):
    def test_short_prefix_and_select(self):
        regions = [
            {"generation_id": "de-1", "countries": ["DE"],
             "bbox": [5.0, 47.0, 16.0, 55.0]},
        ]
        short = plan_autocomplete_regions(
            prefix="a", available_regions=regions)
        self.assertFalse(short["ok"])
        plan = plan_autocomplete_regions(
            prefix="ber", available_regions=regions, countries=["DE"])
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["translations_invented"])
        self.assertEqual(plan["selected_count"], 1)


if __name__ == "__main__":
    unittest.main()
