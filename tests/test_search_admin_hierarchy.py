#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.admin_hierarchy import (  # noqa: E402
    boost_by_admin_containment,
    index_edges,
    walk_ancestors,
)


class SearchAdminHierarchyTest(unittest.TestCase):
    def test_walk_and_boost(self):
        idx = index_edges([
            {"parent_id": "de", "child_id": "be", "level": "country"},
            {"parent_id": "be", "child_id": "berlin", "level": "state"},
            {"parent_id": "de", "child_id": "by", "level": "country"},
        ])
        self.assertEqual(idx["edge_count"], 3)
        walk = walk_ancestors("berlin", idx["parent_of"])
        self.assertEqual(walk["chain"], ["berlin", "be", "de"])
        boosts = boost_by_admin_containment(
            candidate_ids=["de", "by", "munich"],
            focus_id="berlin",
            parent_of=idx["parent_of"],
        )
        self.assertGreater(boosts["boosts"]["de"], 0.0)
        self.assertEqual(boosts["boosts"]["munich"], 0.0)

    def test_cycle_detected(self):
        idx = index_edges([
            {"parent_id": "a", "child_id": "b"},
            {"parent_id": "b", "child_id": "a"},
        ])
        # First parent wins for each child; may not form cycle depending
        # on edge order — force cycle via parent_of map.
        bad = walk_ancestors("a", {"a": "b", "b": "a"})
        self.assertFalse(bad["ok"])
        self.assertTrue(bad["cycle"])


if __name__ == "__main__":
    unittest.main()
