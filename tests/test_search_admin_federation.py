#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.admin_federation import plan_admin_federation  # noqa: E402


class AdminFederationTest(unittest.TestCase):
    def test_country_and_hint(self):
        regions = [
            {"generation_id": "de-1", "countries": ["DE"]},
            {"generation_id": "us-1", "countries": ["US"]},
        ]
        plan = plan_admin_federation(
            admin_codes=["DE", "DE-BE"],
            available_regions=regions,
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["membership_invented"])
        self.assertEqual(plan["admin_hints"], ["DE-BE"])
        ids = {r["generation_id"] for r in plan["selected"]}
        self.assertIn("de-1", ids)
        self.assertNotIn("us-1", ids)


if __name__ == "__main__":
    unittest.main()
