#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.traffic_boundary import (  # noqa: E402
    plan_traffic_coupling,
    validate_traffic_feed,
)


class RoutingTrafficBoundaryTest(unittest.TestCase):
    def test_refuses_osm_and_incomplete(self):
        self.assertFalse(validate_traffic_feed(None)["ready"])
        bad = validate_traffic_feed({
            "dataset_id": "t1",
            "admission_status": "admitted",
            "licence_domain": "osm",
            "update_cadence": "5m",
            "coverage_bbox": [0, 0, 1, 1],
        })
        self.assertFalse(bad["ready"])
        good = validate_traffic_feed({
            "dataset_id": "t1",
            "admission_status": "admitted",
            "licence_domain": "open",
            "update_cadence": "5m",
            "coverage_bbox": [0, 0, 1, 1],
        })
        self.assertTrue(good["ready"])
        plan = plan_traffic_coupling(
            graph_generation_id="g1", traffic_feed=good)
        # plan_traffic_coupling expects raw feed mapping
        plan = plan_traffic_coupling(
            graph_generation_id="g1",
            traffic_feed={
                "dataset_id": "t1",
                "admission_status": "admitted",
                "licence_domain": "open",
                "update_cadence": "5m",
                "coverage_bbox": [0, 0, 1, 1],
            },
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["production_enabled"])
        self.assertIsNone(plan["edge_cost_overrides"])


if __name__ == "__main__":
    unittest.main()
