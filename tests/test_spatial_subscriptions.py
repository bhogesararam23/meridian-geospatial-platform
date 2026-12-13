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

    def test_match_change_diff_layers_and_bbox(self):
        subs = [
            {"id": "de-roads", "bbox": [-75.8, 38.4, -75.0, 39.9],
             "layers": ["roads"]},
            {"id": "de-places", "bbox": [-75.5, 38.6, -75.2, 39.2],
             "layers": ["places"]},
            {"id": "far-roads", "bbox": [-120.0, 30.0, -119.0, 31.0],
             "layers": ["roads"]},
        ]
        diff = {
            "added": ["roads:de"],
            "removed": [],
            "changed": [{"key": "places:de", "cell_delta": 1}],
        }
        layer_only = S.match_change_diff(subs, diff)
        self.assertEqual(layer_only["hit_count"], 3)
        geo = S.match_change_diff(
            subs, diff, event_bbox=[-75.7, 38.5, -75.1, 39.5])
        ids = {h["subscription_id"] for h in geo["hits"]}
        self.assertEqual(ids, {"de-roads", "de-places"})
        self.assertEqual(geo["skipped_non_overlapping_bbox"], 1)


if __name__ == "__main__":
    unittest.main()
