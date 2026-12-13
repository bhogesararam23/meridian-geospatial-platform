#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.traffic_publish_gate import (  # noqa: E402
    gate_traffic_publish,
)


class TrafficPublishGateTest(unittest.TestCase):
    def test_refuses_without_feed(self):
        out = gate_traffic_publish(
            graph_generation_id="g1",
            traffic_feed=None,
        )
        self.assertFalse(out["production_enabled"])
        self.assertFalse(out["edge_costs_invented"])
        self.assertIn("admitted_traffic_feed", out["missing"])

    def test_admitted_still_not_production(self):
        out = gate_traffic_publish(
            graph_generation_id="g1",
            traffic_feed={
                "dataset_id": "tf-1",
                "admission_status": "admitted",
                "licence_domain": "proprietary_admitted",
                "update_cadence": "5m",
                "coverage_bbox": [-1, -1, 1, 1],
            },
            evidence_refs=["ev-1"],
            owner_adr_id="ADR-9999",
        )
        self.assertTrue(out["allowed"])
        self.assertFalse(out["production_enabled"])


if __name__ == "__main__":
    unittest.main()
