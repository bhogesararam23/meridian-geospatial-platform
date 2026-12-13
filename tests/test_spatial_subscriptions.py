#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian import spatial_subscriptions as S  # noqa: E402


class SpatialSubscriptionsTest(unittest.TestCase):
    def test_normalize_and_overlap(self):
        a = S.normalize_subscription({
            "id": "de-roads", "bbox": [-75.8, 38.4, -75.0, 39.9],
            "layers": ["roads"],
        })
        self.assertGreater(a["area_deg2"], 0)
        rep = S.overlap_report([
            a,
            {"id": "de-places", "bbox": [-75.5, 38.6, -75.2, 39.2],
             "layers": ["places"]},
            {"id": "far", "bbox": [-120.0, 30.0, -119.0, 31.0],
             "layers": []},
        ])
        self.assertEqual(rep["overlap_count"], 1)
        self.assertEqual(rep["overlap_pairs"][0]["a"], "de-roads")

    def test_rejects_inverted_bbox(self):
        with self.assertRaises(ValueError):
            S.validate_bbox([-75.0, 39.0, -76.0, 40.0])


if __name__ == "__main__":
    unittest.main()
