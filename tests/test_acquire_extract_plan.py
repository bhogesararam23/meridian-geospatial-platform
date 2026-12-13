#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.extract_plan import (  # noqa: E402
    batch_members,
    plan_from_members,
    resume_plan,
)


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

    def test_resume_and_batch(self):
        plan = plan_from_members([
            {"name": "a.shp", "uncompressed_size": 10},
            {"name": "b.shp", "uncompressed_size": 20},
            {"name": "c.shp", "uncompressed_size": 30},
        ], include_suffixes=(".shp",))
        mid = resume_plan(plan, ["a.shp"])
        self.assertEqual(mid["selected_count"], 2)
        self.assertEqual(mid["completed_count"], 1)
        batch = batch_members(mid, max_members=1)
        self.assertEqual(batch["batch_count"], 1)
        self.assertEqual(batch["batch"][0]["name"], "b.shp")
        self.assertEqual(batch["remaining_after_batch"], 1)


if __name__ == "__main__":
    unittest.main()
