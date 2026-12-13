#!/usr/bin/env python3
"""Isolated SDK map_match_summary helper (no gateway / PG)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sdks" / "python"))
sys.path.insert(0, str(ROOT))

from meridian_client.client import MeridianClient  # noqa: E402


class SdkMapMatchSummaryTest(unittest.TestCase):
    def test_computes_transition_breaks(self):
        s = MeridianClient.map_match_summary({
            "matches": [
                {"edge_id": 1, "from_node": 0, "to_node": 1, "distance_m": 1},
                {"edge_id": 9, "from_node": 8, "to_node": 9, "distance_m": 1},
            ],
        })
        self.assertEqual(s["edge_transition_break_count"], 1)

    def test_prefers_embedded_qc(self):
        s = MeridianClient.map_match_summary({
            "qc": {"match_fraction": 1.0, "edge_transition_break_count": 0},
            "matches": [
                {"edge_id": 1, "from_node": 0, "to_node": 1},
                {"edge_id": 9, "from_node": 8, "to_node": 9},
            ],
        })
        self.assertEqual(s["edge_transition_break_count"], 0)


if __name__ == "__main__":
    unittest.main()
