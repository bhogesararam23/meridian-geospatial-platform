#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.cross_region_aggregate import (  # noqa: E402
    aggregate_region_results,
    merge_digest_sets,
)


class CrossRegionAggregateTest(unittest.TestCase):
    def test_aggregate_and_merge(self):
        results = [
            {"region_id": "6/1/1", "ok": True, "hit_count": 3, "digest": "aa"},
            {"region_id": "6/1/2", "ok": True, "hit_count": 2, "digests": ["bb", "aa"]},
        ]
        agg = aggregate_region_results(results)
        self.assertFalse(agg["executed"])
        self.assertEqual(agg["hit_total"], 5)
        self.assertEqual(agg["ok_count"], 2)
        merged = merge_digest_sets(results)
        self.assertEqual(merged["digest_count"], 2)
        self.assertEqual(set(merged["digests"]), {"aa", "bb"})


if __name__ == "__main__":
    unittest.main()
