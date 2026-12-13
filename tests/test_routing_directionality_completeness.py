#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.directionality_completeness import (  # noqa: E402
    score_directionality_completeness,
)


class DirectionalityCompletenessTest(unittest.TestCase):
    def test_unknown_stays_unknown(self):
        score = score_directionality_completeness(
            graph_id="g1",
            edges=[
                {"edge_id": "e1", "oneway": "yes"},
                {"edge_id": "e2", "oneway": "unknown"},
                {"edge_id": "e3"},
            ],
        )
        self.assertFalse(score["unknown_mapped_to_no"])
        self.assertFalse(score["production_wired"])
        self.assertGreaterEqual(score["counts"]["unknown"], 2)
        self.assertEqual(score["counts"]["yes"], 1)


if __name__ == "__main__":
    unittest.main()
