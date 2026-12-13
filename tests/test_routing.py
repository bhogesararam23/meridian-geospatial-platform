"""GEO-0008 routing correctness tests — synthetic network fixtures.

Covers the Workstream-L fixture list that does not require real data:
connected grid, shortest-vs-fastest, one-way, turn restriction,
disconnected component, grade-separated crossing, dead-end u-turn,
same-edge route, multi-leg path, profile access rules.
"""
from __future__ import annotations

import math
import unittest

from meridian.routing import engine, network

D = 0.001  # ~111 m


def feat(coords, name="Rd", road_class="S1400", oneway="no",
         access_vehicle="yes", access_bicycle="yes",
         access_foot="yes", maxspeed=None, kind="road"):
    return {"parts": [coords], "attrs": {
        "name": name, "road_class": road_class, "road_kind": kind,
        "oneway": oneway, "access_vehicle": access_vehicle,
        "access_bicycle": access_bicycle, "access_foot": access_foot,
        "maxspeed_kmh": maxspeed, "surface": None, "toll": None,
        "source_feature_id": "t1", "licence_domain": "open"}}


def snap(g, ei, frac):
    e = g.edges[ei]
    return {"edge_index": ei, "fraction": frac,
            "point": e["coords"][0]}


def grid():
    """2x2 grid + a disconnected island."""
    feats = [
        feat([(0, 0), (D, 0), (2 * D, 0)], "Main St", "S1400"),
        feat([(0, D), (D, D), (2 * D, D)], "Main St", "S1400"),
        feat([(0, 2 * D), (D, 2 * D), (2 * D, 2 * D)], "Oak Ave", "S1400"),
        feat([(0, 0), (0, D), (0, 2 * D)], "1st St", "S1400"),
        feat([(D, 0), (D, D), (D, 2 * D)], "2nd St", "S1400"),
        feat([(2 * D, 0), (2 * D, D), (2 * D, 2 * D)], "3rd St", "S1400"),
        # disconnected island
        feat([(10 * D, 10 * D), (11 * D, 10 * D)], "Isle Rd", "S1400"),
    ]
    topo = network.build_topology(feats)
    return engine.RoutingGraph.from_topology(topo, "car"), topo


class TestTopology(unittest.TestCase):
    def test_grid_nodes_edges(self):
        g, topo = grid()
        # 9 grid nodes + 2 island = 11; edges: 6 lines * 2 segs? each
        # line has 3 pts -> 2 edges each => 12 + 1 island = 13
        self.assertEqual(topo["stats"]["nodes"], 11)
        self.assertEqual(topo["stats"]["edges"], 13)

    def test_grade_separation_no_false_junction(self):
        # two lines crossing at interior points, no shared vertex
        feats = [
            feat([(0, 0), (2 * D, 0)], "H St"),
            feat([(D, -D), (D, D)], "V Ave"),
        ]
        topo = network.build_topology(feats)
        g = engine.RoutingGraph.from_topology(topo, "car")
        # crossing point (D,0) is interior to both -> only endpoints are
        # nodes: 4 nodes, 2 edges, no shared node
        self.assertEqual(topo["stats"]["nodes"], 4)
        self.assertEqual(topo["stats"]["edges"], 2)
        nodes_used = {e["from_node"] for e in topo["edges"]} | \
                     {e["to_node"] for e in topo["edges"]}
        self.assertEqual(len(nodes_used), 4)

    def test_shared_vertex_creates_junction(self):
        feats = [
            feat([(0, 0), (D, 0)], "H"),
            feat([(D, 0), (D, D)], "V"),
        ]
        topo = network.build_topology(feats)
        self.assertEqual(topo["stats"]["nodes"], 3)
        self.assertEqual(topo["stats"]["edges"], 2)


class TestRouting(unittest.TestCase):
    def setUp(self):
        self.g, self.topo = grid()

    def test_basic_route(self):
        # edge ids: order of topo edges; find edges by name/coords
        # route from (0,0) area to (2D,2D): snap on first/last edges
        # edges 0..5 are the 6 grid lines split into 2 each:
        # 0:(0,0)-(D,0) Main, 1:(D,0)-(2D,0) Main,
        # 2:(0,D)-(D,D), 3:(D,D)-(2D,D),
        # 4:(0,2D)-(D,2D), 5:(D,2D)-(2D,2D),
        # 6:(0,0)-(0,D) 1st, 7:(0,D)-(0,2D),
        # 8:(D,0)-(D,D) 2nd, 9:(D,D)-(D,2D),
        # 10:(2D,0)-(2D,D) 3rd, 11:(2D,D)-(2D,2D), 12 island
        r = self.g.route(snap(self.g, 0, 0.0), snap(self.g, 11, 1.0))
        self.assertIsNotNone(r)
        self.assertGreater(r["cost"], 0)
        # expect ~4 segments of ~111m + turn penalties
        self.assertGreaterEqual(len(r["segments"]), 3)

    def test_disconnected_returns_none(self):
        r = self.g.route(snap(self.g, 0, 0.0), snap(self.g, 12, 0.5))
        self.assertIsNone(r)

    def test_oneway_blocks_reverse(self):
        feats = [
            feat([(0, 0), (D, 0)], "One Way", oneway="yes"),
        ]
        topo = network.build_topology(feats)
        g = engine.RoutingGraph.from_topology(topo, "car")
        # forward snap->snap works; reverse on same edge fails
        fwd = g.route(snap(g, 0, 0.2), snap(g, 0, 0.8))
        self.assertIsNotNone(fwd)
        rev = g.route(snap(g, 0, 0.8), snap(g, 0, 0.2))
        self.assertIsNone(rev)

    def test_turn_restriction(self):
        # L-shape: edge0 (0,0)->(D,0), edge1 (D,0)->(D,D)
        # restrict left turn? compute: arriving eastbound, leaving
        # northbound = left turn -> no_left_turn blocks it
        feats = [
            feat([(0, 0), (D, 0)], "A"),
            feat([(D, 0), (D, D)], "B"),
            feat([(D, 0), (2 * D, 0)], "C"),  # straight option
        ]
        topo = network.build_topology(feats)
        # edge order: 0: A (0,0)-(D,0); 1: B (D,0)-(D,D);
        # 2: C (D,0)-(2D,0) — node at (D,0) shared by all three
        # find node id for (D,0)
        node_coord = (round(D, 6), 0.0)
        via = next(nid for nid, c in topo["nodes"] if c == node_coord)
        # in_edge=edge0 arrives at via going 'f'; out edge1 leaves 'f'
        restrictions = {(via, 0, 1): ["no_left_turn"]}
        g = engine.RoutingGraph.from_topology(topo, "car",
                                              restrictions=restrictions)
        # route A->B should fail (only path is the restricted turn)
        r = g.route(snap(g, 0, 0.5), snap(g, 1, 0.5))
        self.assertIsNone(r)
        # route A->C (straight) works
        r2 = g.route(snap(g, 0, 0.5), snap(g, 2, 0.5))
        self.assertIsNotNone(r2)

    def test_dead_end_uturn(self):
        feats = [
            feat([(0, 0), (D, 0)], "Stub"),
        ]
        topo = network.build_topology(feats)
        g = engine.RoutingGraph.from_topology(topo, "car")
        # route from middle back toward start on same edge: same-edge
        # shortcut handles; route out-and-back needs two edges — build
        # a lollipop: edge in + stub
        feats2 = [
            feat([(0, 0), (D, 0)], "In"),
            feat([(D, 0), (2 * D, 0)], "Stub"),
        ]
        topo2 = network.build_topology(feats2)
        g2 = engine.RoutingGraph.from_topology(topo2, "car")
        # from stub end back to start: must u-turn at (2D,0) dead end
        r = g2.route(snap(g2, 1, 1.0), snap(g2, 0, 0.0))
        self.assertIsNotNone(r)

    def test_same_edge_route(self):
        g, _ = grid()
        r = g.route(snap(g, 0, 0.2), snap(g, 0, 0.7))
        self.assertIsNotNone(r)
        self.assertEqual(len(r["segments"]), 1)
        self.assertAlmostEqual(r["segments"][0]["f1"]
                               - r["segments"][0]["f0"], 0.5, places=3)

    def test_same_edge_oneway_detour(self):
        # start/goal on the SAME oneway edge but backward travel is
        # required — engine must detour around the block, not report
        # no_route (regression: same-edge shortcut used to return None)
        feats = [
            feat([(0, 0), (D, 0)], "One Way", oneway="yes"),   # edge 0
            feat([(D, 0), (D, D)], "B"),                        # edge 1
            feat([(D, D), (0, 0)], "C"),                        # edge 2
        ]
        topo = network.build_topology(feats)
        g = engine.RoutingGraph.from_topology(topo, "car")
        r = g.route(snap(g, 0, 0.8), snap(g, 0, 0.2))
        self.assertIsNotNone(r)
        # detour: ~0.2 + 1 + ~1.41 + 1 + 0.2 edge-lengths >> direct 0.6
        self.assertGreater(len(r["segments"]), 1)

    def test_profile_costs_differ(self):
        g_car = engine.RoutingGraph.from_topology(self.topo, "car")
        g_walk = engine.RoutingGraph.from_topology(self.topo, "pedestrian")
        r_car = g_car.route(snap(g_car, 0, 0), snap(g_car, 11, 1))
        r_walk = g_walk.route(snap(g_walk, 0, 0), snap(g_walk, 11, 1))
        self.assertIsNotNone(r_car)
        self.assertIsNotNone(r_walk)
        self.assertGreater(r_walk["cost"], r_car["cost"])

    def test_access_no_blocks_profile(self):
        feats = [
            feat([(0, 0), (D, 0)], "Private", access_vehicle="no",
                 access_foot="yes"),
        ]
        topo = network.build_topology(feats)
        g_car = engine.RoutingGraph.from_topology(topo, "car")
        g_walk = engine.RoutingGraph.from_topology(topo, "pedestrian")
        self.assertEqual(len(g_car.edges), 0)   # filtered at load
        self.assertEqual(len(g_walk.edges), 1)

    def test_dijkstra_reaches_component(self):
        g, _ = grid()
        # node of (0,0): find via coords
        nid = next(n for n, c in g.nodes.items() if c == (0.0, 0.0))
        dist = g.dijkstra(nid)
        self.assertGreater(len(dist), 5)
        island = next(n for n, c in g.nodes.items()
                      if abs(c[0] - 10 * D) < 1e-6)
        self.assertNotIn(island, dist)

    def test_shortest_excludes_turn_penalty_seconds(self):
        # Two edges meeting at a node; mid→mid shortest cost must equal
        # half+half metres with no +6s turn mix-in.
        feats = [
            feat([(0, 0), (D, 0)], "A"),
            feat([(D, 0), (2 * D, 0)], "B"),
        ]
        topo = network.build_topology(feats)
        g = engine.RoutingGraph.from_topology(topo, "car", "shortest")
        r = g.route(snap(g, 0, 0.5), snap(g, 1, 0.5))
        self.assertIsNotNone(r)
        expect = 0.5 * g.edges[0]["length_m"] + 0.5 * g.edges[1]["length_m"]
        self.assertAlmostEqual(r["cost"], expect, places=6)
        g_fast = engine.RoutingGraph.from_topology(topo, "car", "fastest")
        rf = g_fast.route(snap(g_fast, 0, 0.5), snap(g_fast, 1, 0.5))
        self.assertIsNotNone(rf)
        # fastest still charges the car turn penalty once
        self.assertGreater(rf["cost"], 6.0)


if __name__ == "__main__":
    unittest.main()
