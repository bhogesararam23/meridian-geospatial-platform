#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.fixture_pack import (  # noqa: E402
    inventory_fixture_pack,
    plan_fixture_pack_write,
)


class FixturePackTest(unittest.TestCase):
    def test_inventory_and_write_plan(self):
        inv = inventory_fixture_pack([
            {"fixture_id": "health", "path": "/health", "status": 200},
            {"id": "bad"},
        ])
        self.assertEqual(inv["fixture_count"], 1)
        self.assertFalse(inv["results_invented"])
        plan = plan_fixture_pack_write(
            out_path="fixtures/v1.json",
            inventory=inv,
        )
        self.assertFalse(plan["executed"])
        self.assertGreater(plan["byte_length"], 0)


if __name__ == "__main__":
    unittest.main()
