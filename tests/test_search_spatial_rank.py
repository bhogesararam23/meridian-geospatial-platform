#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.spatial_rank import rank_with_spatial  # noqa: E402


class SearchSpatialRankTest(unittest.TestCase):
    def test_near_beats_far_when_text_tied(self):
        out = rank_with_spatial(
            candidates=[
                {"entity_id": "near", "name": "A", "score": 0.8,
                 "lon": 13.4, "lat": 52.5, "population": 100},
                {"entity_id": "far", "name": "B", "score": 0.8,
                 "lon": 11.5, "lat": 48.1, "population": 1000},
            ],
            query_lon=13.41,
            query_lat=52.51,
            text_weight=0.5,
            spatial_weight=0.4,
            population_weight=0.1,
        )
        self.assertEqual(out["matches"][0]["entity_id"], "near")


if __name__ == "__main__":
    unittest.main()
