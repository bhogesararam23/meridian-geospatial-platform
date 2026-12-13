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
        self.assertTrue(r["cross_licence_domain"])
        self.assertEqual(r["worst_severity"], "high")
        self.assertEqual(r["field_severities"]["name"], "low")
        self.assertIsNotNone(r.get("hierarchy"))

    def test_geometry_conflict_is_high_severity(self):
        sources = [
            {"source_dataset_id": "a", "lat": 39.1, "licence_domain": "us_gov"},
            {"source_dataset_id": "b", "lat": 39.2, "licence_domain": "us_gov"},
        ]
        r = C.summarize_entity_bundle("e2", sources, ["lat"])
        self.assertEqual(r["worst_severity"], "high")
        self.assertEqual(r["field_severities"]["lat"], "high")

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
