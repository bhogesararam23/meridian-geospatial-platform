#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.geographic_query_plan import (  # noqa: E402
    plan_geographic_query,
)


class GeographicQueryPlanTest(unittest.TestCase):
    def test_admin_path_no_hits(self):
        plan = plan_geographic_query(
            available_regions=[
                {"generation_id": "de-1", "countries": ["DE"]},
                {"generation_id": "fr-1", "countries": ["FR"]},
            ],
            admin_codes=["DE"],
            languages=["de"],
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["hits_invented"])
        ids = {r["generation_id"] for r in plan["selected"]}
        self.assertEqual(ids, {"de-1"})


if __name__ == "__main__":
    unittest.main()
