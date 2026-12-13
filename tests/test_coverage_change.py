#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.coverage_change import diff_layer_snapshots  # noqa: E402


class CoverageChangeTest(unittest.TestCase):
    def test_diff_adds_removes_and_deltas(self):
        before = [
            {"layer": "roads", "scope": "de", "cell_count": 10,
             "entity_count": 100, "source_dataset_id": "tiger",
             "updated_at": "2026-01-01"},
            {"layer": "places", "scope": "de", "cell_count": 5,
             "entity_count": 50},
        ]
        after = [
            {"layer": "roads", "scope": "de", "cell_count": 12,
             "entity_count": 110, "source_dataset_id": "tiger",
             "updated_at": "2026-06-01"},
            {"layer": "elev", "scope": "de", "cell_count": 1,
             "entity_count": 1},
        ]
        d = diff_layer_snapshots(before, after)
        self.assertEqual(d["added"], ["elev:de"])
        self.assertEqual(d["removed"], ["places:de"])
        self.assertEqual(d["changed_count"], 1)
        self.assertEqual(d["changed"][0]["cell_delta"], 2)
        self.assertEqual(d["changed"][0]["entity_delta"], 10)
        self.assertTrue(d["changed"][0]["updated_at_changed"])


if __name__ == "__main__":
    unittest.main()
