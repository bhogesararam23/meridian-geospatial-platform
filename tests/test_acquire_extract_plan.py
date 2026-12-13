#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.extract_plan import plan_from_members  # noqa: E402


class ExtractPlanTest(unittest.TestCase):
    def test_selects_shapefile_members(self):
        members = [
            {"name": "roads/", "is_dir": True, "uncompressed_size": 0},
            {"name": "roads/edges.shp", "is_dir": False,
             "uncompressed_size": 100, "compressed_size": 40},
            {"name": "roads/edges.dbf", "is_dir": False,
             "uncompressed_size": 50, "compressed_size": 20},
            {"name": "roads/readme.txt", "is_dir": False,
             "uncompressed_size": 10, "compressed_size": 5},
        ]
        plan = plan_from_members(
            members, include_suffixes=(".shp", ".dbf", ".shx"))
        self.assertEqual(plan["selected_count"], 2)
        names = {m["name"] for m in plan["selected"]}
        self.assertEqual(names, {"roads/edges.shp", "roads/edges.dbf"})
        self.assertEqual(plan["selected_uncompressed_bytes"], 150)

    def test_size_cap(self):
        members = [
            {"name": "big.bin", "is_dir": False, "uncompressed_size": 1_000_000},
        ]
        plan = plan_from_members(members, max_uncompressed_bytes=100)
        self.assertEqual(plan["selected_count"], 0)
        self.assertEqual(plan["skipped"][0]["reason"], "uncompressed_too_large")


if __name__ == "__main__":
    unittest.main()
