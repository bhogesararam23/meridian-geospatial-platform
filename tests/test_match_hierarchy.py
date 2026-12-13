#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.match import hierarchy as H  # noqa: E402


class MatchHierarchyTest(unittest.TestCase):
    def test_coarse_agree_fine_conflict(self):
        sources = [
            {"source_dataset_id": "a", "country": "US", "admin1": "DE",
             "locality": "Wilmington"},
            {"source_dataset_id": "b", "country": "US", "admin1": "DE",
             "locality": "Wilmington DE"},
        ]
        r = H.level_agreement(sources)
        self.assertEqual(r["first_conflict_level"], "locality")
        self.assertTrue(r["coarser_agree"])

    def test_country_conflict(self):
        sources = [
            {"source_dataset_id": "a", "country": "US"},
            {"source_dataset_id": "b", "country": "CA"},
        ]
        r = H.level_agreement(sources)
        self.assertEqual(r["first_conflict_level"], "country")
        self.assertTrue(r["coarser_agree"])  # nothing coarser


if __name__ == "__main__":
    unittest.main()
