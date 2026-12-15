#!/usr/bin/env python3
"""Structured routing assumptions + strict_direction (#46)."""
from __future__ import annotations

import unittest

from meridian.routing import engine, network
from meridian.routing.service import (
    assemble_route, exploratory_assumptions,
)

D = 0.001


def feat(coords, name="Rd", road_class="S1400", oneway="no"):
    return {"parts": [coords], "attrs": {
        "name": name, "road_class": road_class, "road_kind": "road",
        "oneway": oneway, "access_vehicle": "yes",
        "access_bicycle": "yes", "access_foot": "yes",
        "maxspeed_kmh": None, "surface": None, "toll": None,
        "source_feature_id": "t1", "licence_domain": "open"}}


class AssumptionsTest(unittest.TestCase):
    def test_unknown_share_and_assumptions(self):
        feats = [
            feat([(0, 0), (D, 0)], "Known", oneway="no"),
            feat([(D, 0), (2 * D, 0)], "Unknown", oneway="unknown"),
        ]
        topo = network.build_topology(feats)
        g = engine.RoutingGraph.from_topology(topo, "car")
        self.assertTrue(g.direction_unknown)
        # route across both edges: start at frac 0 on edge0, end frac 1 on edge1
        # Find edges by oneway
        known_i = next(i for i, e in enumerate(g.edges)
                       if e.get("oneway") == "no")
        unk_i = next(i for i, e in enumerate(g.edges)
                     if e.get("oneway") == "unknown")
        path = g.route(
            {"edge_index": known_i, "fraction": 0.0,
             "point": g.edges[known_i]["coords"][0]},
            {"edge_index": unk_i, "fraction": 1.0,
             "point": g.edges[unk_i]["coords"][-1]},
        )
        self.assertIsNotNone(path)
        asm = assemble_route(g, path)
        self.assertGreater(asm["unknown_direction_m"], 0)
        self.assertIn("oneway", asm["edge_refs"][0])
        quality = exploratory_assumptions(
            g,
            unknown_direction_m=asm["unknown_direction_m"],
            total_distance_m=asm["distance_m"],
        )
        codes = {a["code"] for a in quality["assumptions"]}
        self.assertIn("unknown_direction_both_ways", codes)
        self.assertIn("estimated_speeds", codes)
        self.assertEqual(quality["routing_quality"], "exploratory")
        self.assertGreater(quality["unknown_direction_share"], 0)
        self.assertLessEqual(quality["unknown_direction_share"], 1)

    def test_strict_direction_excludes_unknown(self):
        feats = [
            feat([(0, 0), (D, 0)], "Unknown only", oneway="unknown"),
        ]
        topo = network.build_topology(feats)
        g_loose = engine.RoutingGraph.from_topology(topo, "car")
        g_strict = engine.RoutingGraph.from_topology(
            topo, "car", strict_direction=True)
        self.assertTrue(g_loose.direction_unknown)
        self.assertTrue(g_strict.strict_direction)
        # Loose graph has adjacency; strict has none for unknown-only
        self.assertTrue(any(g_loose.adj.values()))
        self.assertFalse(any(g_strict.adj.values()))
        # Loose can route along the single edge
        path = g_loose.route(
            {"edge_index": 0, "fraction": 0.0},
            {"edge_index": 0, "fraction": 1.0},
        )
        self.assertIsNotNone(path)
        path_s = g_strict.route(
            {"edge_index": 0, "fraction": 0.0},
            {"edge_index": 0, "fraction": 1.0},
        )
        # Same-edge may still work via direct segment; ensure unknown
        # dirs are empty under strict
        self.assertEqual(engine._edge_dirs(g_strict.edges[0],
                                           strict_direction=True), [])


if __name__ == "__main__":
    unittest.main()
