#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.routing import map_match_qc as qc  # noqa: E402


class MapMatchQcTest(unittest.TestCase):
    def test_summarize_and_gaps(self):
        result = {
            "method": "viterbi-hmm",
            "quality": "good",
            "matched": [
                {"edge_id": 1, "distance_m": 4.0},
                None,
                None,
                {"edge_id": 2, "distance_m": 10.0},
                {"edge_id": 3, "distance_m": 6.0},
            ],
        }
        s = qc.summarize_map_match(result)
        self.assertEqual(s["matched_count"], 3)
        self.assertEqual(s["unmatched_count"], 2)
        self.assertEqual(s["longest_gap"], 2)
        self.assertEqual(s["gap_run_count"], 1)
        self.assertEqual(s["snap_distance_m"]["max"], 10.0)
        self.assertAlmostEqual(s["snap_distance_m"]["median"], 6.0)

    def test_compare_methods(self):
        g = {"matched": [{"edge_id": 1, "distance_m": 8.0}, None]}
        h = {"matched": [
            {"edge_id": 1, "distance_m": 5.0},
            {"edge_id": 2, "distance_m": 5.0},
        ]}
        c = qc.compare_methods(g, h)
        self.assertEqual(c["matched_delta"], 1)

    def test_prefers_matches_list_when_matched_is_count(self):
        result = {
            "matched": 2,
            "matches": [
                {"edge_id": 1, "distance_m": 3.0},
                None,
                {"edge_id": 2, "distance_m": 9.0},
            ],
            "quality": "degraded",
        }
        s = qc.summarize_map_match(result)
        self.assertEqual(s["point_count"], 3)
        self.assertEqual(s["matched_count"], 2)
        self.assertEqual(s["longest_gap"], 1)


if __name__ == "__main__":
    unittest.main()
