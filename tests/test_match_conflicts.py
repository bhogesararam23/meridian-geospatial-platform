#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.match import conflicts as C  # noqa: E402


class MatchConflictsTest(unittest.TestCase):
    def test_detects_name_conflict(self):
        sources = [
            {"source_dataset_id": "a", "name": "Wilmington",
             "licence_domain": "us_gov", "population": 70000},
            {"source_dataset_id": "b", "name": "Wilmington DE",
             "licence_domain": "open", "population": 70000},
        ]
        r = C.summarize_entity_bundle("e1", sources, ["name", "population"])
        self.assertTrue(r["has_conflicts"])
        by_field = {f["field"]: f for f in r["fields"]}
        self.assertTrue(by_field["name"]["conflict"])
        self.assertFalse(by_field["population"]["conflict"])
        self.assertTrue(by_field["population"]["agreement"])
        self.assertEqual(sorted(r["licence_domains"]), ["open", "us_gov"])

    def test_missing_not_conflict(self):
        sources = [
            {"source_dataset_id": "a", "name": "X"},
            {"source_dataset_id": "b"},
        ]
        r = C.compare_assertions(sources, ["name"])
        self.assertFalse(r["has_conflicts"])
        self.assertEqual(r["fields"][0]["missing_sources"], ["b"])


if __name__ == "__main__":
    unittest.main()
