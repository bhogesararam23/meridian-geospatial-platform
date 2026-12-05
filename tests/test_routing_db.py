#!/usr/bin/env python3
"""GEO-0008: routing service + graph-generation DB tests.

Builds a tiny synthetic road grid directly in PostGIS (no TIGER data
required) and exercises snap / route / matrix / nearest / isochrone /
map-match through RoutingService, plus workflow-stage activation
behaviour. Skips loudly when PostGIS is unavailable."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import (requires_pg, fresh_conn,  # noqa: E402
                     assert_scratch_db)

# ~85 m E-W steps, ~111 m N-S steps near Wilmington, DE
NODES = {
    0: (-75.5000, 39.7000), 1: (-75.4990, 39.7000),
    2: (-75.4980, 39.7000),
    3: (-75.5000, 39.7010), 4: (-75.4990, 39.7010),
    5: (-75.4980, 39.7010),
}
# (edge_id, from, to, oneway)
EDGES = [
    (0, 0, 1, "no"), (1, 1, 2, "yes"),   # e1 oneway 1->2
    (2, 3, 4, "no"), (3, 4, 5, "no"),
    (4, 0, 3, "no"), (5, 1, 4, "no"), (6, 2, 5, "no"),
]


GID = "11111111-1111-1111-1111-111111111111"


def _insert_graph(conn, gid=GID):
    conn.execute(
        "INSERT INTO routing_graph_generations"
        " (generation_id, source_dataset_id, graph_schema_version,"
        "  engine_version, profile_version, status, node_count,"
        "  edge_count, licence_domains, created_by, activated_at)"
        " VALUES (%s,'test','1','test','meridian-costing/1.0','active',"
        " 6,7,'{open}','test',clock_timestamp())",
        (gid,))
    for nid, (lon, lat) in NODES.items():
        conn.execute(
            "INSERT INTO routing_nodes (generation_id,node_id,point,degree)"
            " VALUES (%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),4)",
            (gid, nid, lon, lat))
    for eid, a, b, ow in EDGES:
        (x1, y1), (x2, y2) = NODES[a], NODES[b]
        conn.execute(
            "INSERT INTO routing_edges"
            " (generation_id,edge_id,from_node,to_node,geom,length_m,"
            "  road_class,oneway,access_vehicle,access_bicycle,"
            "  access_foot,licence_domain,name)"
            " VALUES (%s,%s,%s,%s,"
            "  ST_SetSRID(ST_MakeLine(ST_MakePoint(%s,%s),"
            "   ST_MakePoint(%s,%s)),4326),%s,'S1400',%s,"
            "  'unknown','unknown','unknown','open','Test St')",
            (gid, eid, a, b, x1, y1, x2, y2, 100.0, ow))
    conn.commit()


@requires_pg
class RoutingServiceDbTest(unittest.TestCase):
    def setUp(self):
        from meridian.routing.service import RoutingService
        self.conn = fresh_conn()
        assert_scratch_db(self.conn)
        # routing tables only — full canonical truncate is slow and
        # unrelated to these tests
        self.conn.execute(
            "TRUNCATE routing_turn_restrictions, routing_edges,"
            " routing_nodes, routing_graph_generations CASCADE")
        self.conn.commit()
        _insert_graph(self.conn)
        self.svc = RoutingService(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_snap_nearest_edge(self):
        s = self.svc.nearest(-75.4995, 39.7005, limit=3)
        self.assertNotIn("error", s)
        self.assertTrue(s["results"])
        self.assertLessEqual(s["results"][0]["distance_m"], 60.0)

    def test_snap_too_far(self):
        r = self.svc.route([[-80.0, 40.0], [-75.4990, 39.7000]],
                           generation_id=GID)
        self.assertEqual(r.get("error"), "no_nearby_network")

    def test_route_across_grid(self):
        # west edge midpoint -> east edge midpoint: ~3 legs of ~85-111 m
        r = self.svc.route([[-75.5000, 39.7005], [-75.4980, 39.7005]],
                           profile="car", generation_id=GID)
        self.assertNotIn("error", r)
        self.assertEqual(len(r["legs"]), 1)
        self.assertGreater(r["distance_m"], 200.0)
        self.assertGreater(r["duration_s"], 0.0)
        geom = r["legs"][0]["geometry"]
        self.assertEqual(geom["type"], "LineString")
        self.assertGreater(len(geom["coordinates"]), 2)
        self.assertTrue(r["waypoints"])

    def test_route_alternatives_on_db_graph(self):
        pts = [[-75.5000, 39.7005], [-75.4980, 39.7005]]
        base = self.svc.route(pts, profile="car", generation_id=GID)
        self.assertEqual(base["alternatives"], [])
        r = self.svc.route(pts, profile="car", generation_id=GID, alternatives=2)
        self.assertNotIn("error", r)
        self.assertGreaterEqual(len(r["alternatives"]), 1)
        self.assertEqual(r["distance_m"], base["distance_m"],
                         "the primary route must not change when alternatives are requested")
        for a in r["alternatives"]:
            self.assertLessEqual(a["stretch"], 1.5)
            self.assertLessEqual(a["shared_fraction"], 0.7)
            self.assertNotEqual(a["legs"][0]["geometry"], r["legs"][0]["geometry"])
        self.assertFalse(any("not implemented" in w for w in r["warnings"]))

    def test_route_oneway_detour(self):
        # Snap on e1 (oneway 1->2). Heading "back" west must detour
        # around the block via the top row: distance >> 85 m direct.
        r = self.svc.route([[-75.4985, 39.7000], [-75.5000, 39.7000]],
                           profile="car", generation_id=GID)
        self.assertNotIn("error", r)
        # detour ~ 4+ edges * ~100 m
        self.assertGreater(r["distance_m"], 300.0)

    def test_route_no_path_isolated(self):
        # node far away not in graph -> snap fails
        r = self.svc.route([[-75.4990, 39.7000], [-75.0, 40.0]],
                           generation_id=GID)
        self.assertIn(r.get("error"), ("no_nearby_network", "no_route"))

    def test_bad_profile_and_objective(self):
        r = self.svc.route([[-75.5000, 39.7000], [-75.4980, 39.7000]],
                           profile="hoverboard", generation_id=GID)
        self.assertEqual(r.get("error"), "unsupported_profile")
        r = self.svc.route([[-75.5000, 39.7000], [-75.4980, 39.7000]],
                           objective="scenic", generation_id=GID)
        self.assertEqual(r.get("error"), "unsupported_objective")

    def test_matrix(self):
        m = self.svc.matrix([[-75.5000, 39.7000]],
                            [[-75.4980, 39.7000]],
                            profile="car", generation_id=GID)
        self.assertNotIn("error", m)
        cell = m["matrix"][0][0]
        self.assertTrue(cell["reachable"])
        self.assertGreater(cell["distance_m"], 150.0)

    def test_isochrone(self):
        r = self.svc.isochrone(-75.4995, 39.7005, profile="car",
                               cost_s=120.0, generation_id=GID)
        self.assertNotIn("error", r)
        self.assertGreater(r["reached_nodes"], 0)
        self.assertTrue(r["features"])

    def test_map_match(self):
        # trace along the bottom row west->east
        pts = [[-75.5000 + i * 0.0004, 39.7000] for i in range(6)]
        r = self.svc.map_match(pts, profile="car", generation_id=GID)
        self.assertNotIn("error", r)
        self.assertTrue(r.get("matched") or r.get("features")
                        or r.get("geometry"))

    def test_no_active_graph(self):
        # retire the only generation -> no active graph
        self.conn.execute(
            "UPDATE routing_graph_generations SET status='retired'"
            " WHERE generation_id=%s", (GID,))
        self.conn.commit()
        r = self.svc.route([[-75.5000, 39.7000], [-75.4980, 39.7000]])
        self.assertEqual(r.get("error"), "no_active_graph")


@requires_pg
class RoutingServerDbTest(unittest.TestCase):
    """FastAPI surface over the same synthetic grid."""

    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from meridian.routing.server import app
        cls.client = TestClient(app)

    def setUp(self):
        self.conn = fresh_conn()
        assert_scratch_db(self.conn)
        self.conn.execute(
            "TRUNCATE routing_turn_restrictions, routing_edges,"
            " routing_nodes, routing_graph_generations CASCADE")
        self.conn.commit()
        _insert_graph(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_health_and_profiles(self):
        self.assertEqual(self.client.get("/health").json()["status"],
                         "ok")
        p = self.client.get("/v1/routing/profiles").json()
        self.assertIn("car", p["profiles"])
        self.assertIn("estimated", p["speed_source"])

    def test_route_endpoint(self):
        r = self.client.post("/v1/routing/route", json={
            "coordinates": [[-75.5000, 39.7000], [-75.4980, 39.7000]],
            "profile": "car"})
        self.assertEqual(r.status_code, 200)
        j = r.json()
        self.assertGreater(j["distance_m"], 100.0)
        self.assertTrue(j["legs"])

    def test_route_endpoint_alternatives(self):
        r = self.client.post("/v1/routing/route", json={
            "coordinates": [[-75.5000, 39.7005], [-75.4980, 39.7005]],
            "profile": "car", "alternatives": 2})
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.json()["alternatives"]), 1)

    def test_route_validation_errors(self):
        r = self.client.post("/v1/routing/route", json={
            "coordinates": [[-75.5, 39.7]], "profile": "car"})
        self.assertEqual(r.status_code, 422)
        r = self.client.post("/v1/routing/route", json={
            "coordinates": [[-75.5, 39.7], [-75.49, 39.7]],
            "profile": "car", "objective": "scenic"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("detail", r.json())

    def test_nearest_and_matrix(self):
        n = self.client.get("/v1/routing/nearest",
                            params={"lon": -75.4995, "lat": 39.7005})
        self.assertEqual(n.status_code, 200)
        self.assertTrue(n.json()["results"])
        m = self.client.post("/v1/routing/matrix", json={
            "sources": [[-75.5000, 39.7000]],
            "targets": [[-75.4980, 39.7000]]})
        self.assertEqual(m.status_code, 200)
        self.assertTrue(m.json()["matrix"][0][0]["reachable"])


if __name__ == "__main__":
    unittest.main()
