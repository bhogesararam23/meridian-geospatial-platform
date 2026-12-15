#!/usr/bin/env python3
"""Issue #55 — partition rejection accounting aggregation."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.tile import geom as tgeom  # noqa: E402
from meridian.tile.engine import TileBuildService  # noqa: E402
from meridian.tile.matrix import MATRICES  # noqa: E402
from meridian.tile.rejection_stats import (  # noqa: E402
    aggregate_partition_accounting,
    partition_features_rejected,
    rejection_ratio_from_manifest,
)


def _feat(geom):
    return {"type": "Feature", "geometry": geom,
            "properties": {"entity_class": "admin"}}


WEBMERC = MATRICES["webmerc"]


class AggregatePartitionAccountingTest(unittest.TestCase):
    def test_legacy_capped_features_summed(self):
        parts = [
            {"zoom": 6, "features_seen": 10, "excluded": 1, "clipped": 3,
             "capped_features": 2, "geometry": {"fanout_exceeded": 2}},
            {"zoom": 7, "features_seen": 5, "excluded": 0, "clipped": 1,
             "features_rejected": 1, "geometry": {"vertex_budget": 1}},
        ]
        self.assertEqual(partition_features_rejected(parts[0]), 2)
        agg = aggregate_partition_accounting(parts)
        self.assertEqual(agg["features_seen"], 15)
        self.assertEqual(agg["excluded"], 1)
        self.assertEqual(agg["clipped"], 4)
        self.assertEqual(agg["features_rejected"]["total"], 3)
        self.assertEqual(agg["features_rejected"]["reasons"],
                         {"fanout_exceeded": 2, "vertex_budget": 1})
        self.assertEqual(
            agg["features_rejected"]["by_zoom"]["6"]["features_rejected"], 2)
        self.assertEqual(
            agg["features_rejected"]["by_zoom"]["7"]["features_rejected"], 1)

    def test_world_polygon_partition_reports_fanout_rejection(self):
        """Oversized polygon is rejected — manifest accounting must show it."""
        world = {"type": "Polygon", "coordinates": [[
            [-170, -60], [170, -60], [170, 60], [-170, 60], [-170, -60]]]}
        pf = tgeom.prepare_feature(_feat(world), WEBMERC)
        svc = TileBuildService.__new__(TileBuildService)
        placed = svc.place_feature(pf, WEBMERC, 10, max_tiles=10)
        self.assertEqual(placed["status"], "rejected")
        self.assertEqual(placed["reason"], "fanout_exceeded")
        part = {
            "zoom": 10,
            "features_seen": 1,
            "excluded": 0,
            "clipped": 0,
            "features_rejected": 1,
            "geometry": {"fanout_exceeded": 1},
        }
        agg = aggregate_partition_accounting([part])
        self.assertEqual(agg["features_rejected"]["total"], 1)
        self.assertEqual(agg["features_rejected"]["reasons"],
                         {"fanout_exceeded": 1})
        ratio = rejection_ratio_from_manifest(agg)
        self.assertAlmostEqual(ratio, 1.0)


if __name__ == "__main__":
    unittest.main()