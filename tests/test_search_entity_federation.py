#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.entity_federation import plan_entity_federation  # noqa: E402


class EntityFederationTest(unittest.TestCase):
    def test_country_select(self):
        regions = [
            {"generation_id": "de-1", "countries": ["DE"],
             "bbox": [5.0, 47.0, 16.0, 55.0]},
            {"generation_id": "fr-1", "countries": ["FR"],
             "bbox": [-5.0, 41.0, 10.0, 51.0]},
        ]
        plan = plan_entity_federation(
            entity_hint={"name": "Berlin", "countries": ["DE"]},
            available_regions=regions,
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["membership_invented"])
        ids = {r["generation_id"] for r in plan["selected"]}
        self.assertIn("de-1", ids)
        self.assertNotIn("fr-1", ids)


if __name__ == "__main__":
    unittest.main()
