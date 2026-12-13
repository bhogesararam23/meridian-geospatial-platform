#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.entity_resolution import (  # noqa: E402
    resolve_entities,
    score_candidate,
)


class SearchEntityResolutionTest(unittest.TestCase):
    def test_ranks_near_duplicate(self):
        cands = [
            {"entity_id": "1", "name": "Berlin", "lon": 13.4, "lat": 52.5},
            {"entity_id": "2", "name": "Berlin Mitte", "lon": 13.4, "lat": 52.52},
            {"entity_id": "3", "name": "Munich", "lon": 11.5, "lat": 48.1},
        ]
        out = resolve_entities(
            query_name="Berlin",
            candidates=cands,
            query_lon=13.41,
            query_lat=52.51,
            limit=5,
        )
        self.assertFalse(out["merged"])
        self.assertEqual(out["top"]["entity_id"], "1")
        self.assertGreater(out["top"]["score"], 0.5)
        ids = [m["entity_id"] for m in out["matches"]]
        self.assertNotIn("3", ids)

    def test_name_only(self):
        s = score_candidate(
            query_name="Frankfurt",
            candidate={"name": "Frankfurt am Main", "entity_id": "f"},
        )
        self.assertGreater(s["name_score"], 0.0)
        self.assertIsNone(s["distance_m"])


if __name__ == "__main__":
    unittest.main()
