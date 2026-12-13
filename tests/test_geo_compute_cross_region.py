#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute import (  # noqa: E402
    merge_region_hits,
    regions_for_bbox,
    regions_for_point,
)


class CrossRegionTest(unittest.TestCase):
    def test_bbox_and_point(self):
        bb = regions_for_bbox(
            base_zoom=8, west=-75.8, south=38.4, east=-75.0, north=39.9,
        )
        self.assertTrue(bb["ok"])
        self.assertGreaterEqual(bb["region_count"], 1)
        pt = regions_for_point(base_zoom=8, lon=-75.5, lat=39.0)
        self.assertEqual(pt["region_count"], 1)
        self.assertIn(pt["region_ids"][0], bb["region_ids"])

    def test_merge_dedup_and_limit(self):
        blocks = [
            {"hits": [{"id": "a"}, {"id": "b"}]},
            {"results": [{"id": "b"}, {"id": "c"}]},
        ]
        m = merge_region_hits(blocks)
        self.assertEqual(m["hit_count"], 3)
        self.assertEqual(m["skipped_dup"], 1)
        lim = merge_region_hits(blocks, limit=2)
        self.assertEqual(lim["hit_count"], 2)
        self.assertTrue(lim["truncated_by_limit"])


if __name__ == "__main__":
    unittest.main()
