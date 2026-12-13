#!/usr/bin/env python3
"""Sparse routing fixtures + differential smoke."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import disconnected_differential as DD  # noqa: E402
from meridian.routing import oneway_differential as OD  # noqa: E402
from meridian.routing import sparse_fixtures as SF  # noqa: E402
from meridian.routing.graph_qc import validate_edge_records  # noqa: E402
from meridian.routing.turn_qc import validate_restrictions  # noqa: E402


class SparseFixturesTest(unittest.TestCase):
    def test_catalogue_and_structure(self):
        cat = SF.catalogue()
        self.assertGreaterEqual(len(cat["fixtures"]), 5)
        for builder in (
            SF.line_bidirectional,
            SF.line_forward_only,
            SF.two_components,
            SF.high_latitude_line,
            SF.turn_restriction_t,
        ):
            doc = builder()
            v = validate_edge_records(doc["edges"])
            self.assertTrue(v["ok"], v)

    def test_turn_fixture_kinds(self):
        doc = SF.turn_restriction_t()
        rows = [
            {
                "via_node": r[0],
                "in_edge_id": r[1],
                "out_edge_id": r[2],
                "kind": r[3],
            }
            for r in doc["restrictions"]
        ]
        edge_ids = [e["edge_id"] for e in doc["edges"]]
        node_ids = [n[0] for n in doc["nodes"]]
        t = validate_restrictions(rows, edge_ids=edge_ids, node_ids=node_ids)
        self.assertTrue(t["ok"], t)

    def test_differential_smoke_with_synthetic_costs(self):
        # Synthetic OD costs: exploratory vs asserted oneway
        one = OD.compare_route_costs({"cost": 10}, {"error": "no_path"})
        self.assertTrue(one["directionality_effect_detected"])
        disc = DD.compare_expect_unreachable({"error": "no_nearby_network"})
        self.assertTrue(disc["ok"])
        lat = SF.high_latitude_line()
        self.assertEqual(lat["nodes"][0][2], 75.0)


if __name__ == "__main__":
    unittest.main()
