#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.access_completeness import (  # noqa: E402
    score_access_completeness,
)


class AccessCompletenessTest(unittest.TestCase):
    def test_unknown_stays(self):
        score = score_access_completeness(
            graph_id="g1",
            edges=[
                {"edge_id": "e1", "bicycle": "yes", "foot": "unknown"},
                {"edge_id": "e2"},
            ],
        )
        self.assertFalse(score["unknown_mapped_to_no"])
        self.assertFalse(score["sidewalks_invented"])
        self.assertEqual(score["by_key"]["bicycle"]["present"], 1)
        self.assertEqual(score["by_key"]["foot"]["unknown"], 1)
        self.assertEqual(score["by_key"]["foot"]["missing"], 1)


if __name__ == "__main__":
    unittest.main()
