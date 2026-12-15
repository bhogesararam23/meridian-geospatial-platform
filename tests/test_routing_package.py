#!/usr/bin/env python3
"""GEO-0009 workstream C: offline routing graph packages.

Two layers:
- pure-Python: hand-built package file -> OfflineRoutingService route /
  nearest / matrix / isochrone / map-match (no PostGIS needed);
- DB-backed: export the synthetic grid generation on the scratch DB,
  verify integrity, tamper detection, bbox clipping, and parity with
  the online RoutingService.
"""
import gzip
import json
from gzip import BadGzipFile
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, fresh_conn, assert_scratch_db  # noqa: E402
from meridian.routing import package  # noqa: E402
from meridian.routing.offline import OfflineRoutingService  # noqa: E402

# ~85 m E-W steps near Wilmington, DE (same grid as test_routing_db)
NODES = [[0, -75.5000, 39.7000], [1, -75.4990, 39.7000],
         [2, -75.4980, 39.7000]]
EDGES = [
    {"edge_id": 0, "from_node": 0, "to_node": 1,
     "coords": [[-75.5000, 39.7000], [-75.4990, 39.7000]],
     "length_m": 85.0, "road_class": "S1400", "road_kind": "road",
     "name": "Test St", "oneway": "no",
     "access_vehicle": "unknown", "access_bicycle": "unknown",
     "access_foot": "unknown", "maxspeed_kmh": None, "surface": None,
     "toll": None, "source_feature_id": None,
     "licence_domain": "open"},
    {"edge_id": 1, "from_node": 1, "to_node": 2,
     "coords": [[-75.4990, 39.7000], [-75.4980, 39.7000]],
     "length_m": 85.0, "road_class": "S1400", "road_kind": "road",
     "name": "Test St", "oneway": "no",
     "access_vehicle": "unknown", "access_bicycle": "unknown",
     "access_foot": "unknown", "maxspeed_kmh": None, "surface": None,
     "toll": None, "source_feature_id": None,
     "licence_domain": "open"},
]


def _write_pkg(path: Path, payload=None, meta_extra=None):
    payload = payload or {"nodes": NODES, "edges": EDGES,
                          "restrictions": []}
    meta = {"format": package.FORMAT_ID, "version": package.FORMAT_VERSION,
            "generation_id": "test-gen", "licence_domains": ["open"],
            "payload_sha256": package._sha256(payload)}
    meta.update(meta_extra or {})
    doc = {"format": package.FORMAT_ID,
           "version": package.FORMAT_VERSION, "meta": meta,
           "payload": payload}
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(doc, f)
    return path


class OfflineServicePureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pkg = _write_pkg(Path(self.tmp.name) / "tiny.mrgpkg.json.gz")
        self.svc = OfflineRoutingService(str(self.pkg))

    def tearDown(self):
        self.tmp.cleanup()

    def test_verify_ok(self):
        v = package.verify(str(self.pkg))
        self.assertTrue(v["ok"], v)
        self.assertEqual(v["generation_id"], "test-gen")

    def test_route_end_to_end(self):
        r = self.svc.route([[-75.5000, 39.7000], [-75.4980, 39.7000]],
                           profile="car")
        self.assertNotIn("error", r)
        self.assertTrue(r["offline"])
        self.assertEqual(len(r["legs"]), 1)
        self.assertGreater(r["distance_m"], 150.0)
        self.assertLess(r["distance_m"], 220.0)
        self.assertEqual(r["legs"][0]["geometry"]["type"], "LineString")
        self.assertTrue(any("planar" in w for w in r["warnings"]))
        self.assertTrue(r["package"]["sha256"])

    def test_route_mid_edge_snap(self):
        # mid-edge to mid-edge on the same edge: direct partial traversal
        r = self.svc.route([[-75.4997, 39.7000], [-75.4993, 39.7000]],
                           profile="car")
        self.assertNotIn("error", r)
        self.assertLess(r["distance_m"], 60.0)

    def test_route_no_nearby_network(self):
        r = self.svc.route([[-80.0, 40.0], [-75.4990, 39.7000]],
                           profile="car")
        self.assertEqual(r.get("error"), "no_nearby_network")

    def test_bad_inputs(self):
        self.assertEqual(self.svc.route([[0, 0]], "car").get("error"),
                         "waypoint_count")
        self.assertEqual(self.svc.route(
            [[-75.5, 39.7], [-75.49, 39.7]], "hoverboard").get("error"),
            "unsupported_profile")
        self.assertEqual(self.svc.route(
            [[-75.5, 39.7], [-75.49, 39.7]], "car",
            objective="scenic").get("error"), "unsupported_objective")

    def test_matrix_reachable(self):
        m = self.svc.matrix([[-75.5000, 39.7000]],
                            [[-75.4980, 39.7000]], profile="car")
        self.assertNotIn("error", m)
        cell = m["matrix"][0][0]
        self.assertTrue(cell["reachable"])
        self.assertGreater(cell["distance_m"], 150.0)

    def test_nearest(self):
        n = self.svc.nearest(-75.4995, 39.7005, limit=3)
        self.assertFalse(n.get("results") == [])
        self.assertLessEqual(n["results"][0]["distance_m"], 60.0)
        self.assertIn("fraction", n["results"][0])

    def test_isochrone(self):
        r = self.svc.isochrone(-75.4995, 39.7005, profile="car",
                               cost_s=30.0)
        self.assertNotIn("error", r)
        self.assertEqual(r["geometry_kind"], "network_reachability")
        self.assertGreater(r["reached_edges"], 0)

    def test_map_match(self):
        pts = [[-75.5000 + i * 0.0004, 39.7000] for i in range(4)]
        r = self.svc.map_match(pts, profile="car")
        self.assertNotIn("error", r)
        self.assertTrue(r["matched"] >= 2)
        self.assertIn(r["method"], ("viterbi-hmm", "greedy"))

    def test_tampered_payload_fails_verify_and_load(self):
        doc = package._read_doc(str(self.pkg))
        doc["payload"]["edges"][0]["length_m"] = 1.0  # tamper
        bad = Path(self.tmp.name) / "bad.mrgpkg.json.gz"
        with gzip.open(bad, "wt", encoding="utf-8") as f:
            json.dump(doc, f)
        self.assertFalse(package.verify(str(bad))["ok"])
        with self.assertRaises(ValueError):
            OfflineRoutingService(str(bad))

    def test_corrupt_file_rejected(self):
        bad = Path(self.tmp.name) / "junk.mrgpkg.json.gz"
        bad.write_bytes(b"not gzip at all")
        v = package.verify(str(bad))
        self.assertFalse(v["ok"])
        with self.assertRaises(BadGzipFile):
            package.load(str(bad))


@requires_pg
class PackageExportDbTest(unittest.TestCase):
    def setUp(self):
        from test_routing_db import _insert_graph, GID
        self.GID = GID
        self.conn = fresh_conn()
        assert_scratch_db(self.conn)
        self.conn.execute(
            "TRUNCATE routing_turn_restrictions, routing_edges,"
            " routing_nodes, routing_graph_generations CASCADE")
        self.conn.commit()
        _insert_graph(self.conn)
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_export_verify_load_route_parity(self):
        out = Path(self.tmp.name) / "grid.mrgpkg.json.gz"
        meta = package.export(self.conn, self.GID, str(out))
        self.assertEqual(meta["counts"]["nodes"], 6)
        self.assertEqual(meta["counts"]["edges"], 7)
        self.assertEqual(meta["counts"]["restrictions"], 0)
        self.assertIn("open", meta["licence_domains"])

        v = package.verify(str(out))
        self.assertTrue(v["ok"], v)

        offline = OfflineRoutingService(str(out))
        coords = [[-75.5000, 39.7005], [-75.4980, 39.7005]]
        ro = offline.route(coords, profile="car")
        self.assertNotIn("error", ro)

        from meridian.routing.service import RoutingService
        online = RoutingService(self.conn)
        rn = online.route(coords, profile="car", generation_id=self.GID)
        self.assertNotIn("error", rn)
        # same graph, same profile -> distances should agree closely
        # (snapping differs: planar vs PostGIS geodesic)
        self.assertAlmostEqual(ro["distance_m"], rn["distance_m"],
                               delta=rn["distance_m"] * 0.05 + 5.0)
        self.assertAlmostEqual(ro["duration_s"], rn["duration_s"],
                               delta=rn["duration_s"] * 0.05 + 1.0)

        m = offline.matrix(coords[:1], coords[1:], profile="car")
        self.assertTrue(m["matrix"][0][0]["reachable"])
        n = offline.nearest(-75.4995, 39.7005)
        self.assertTrue(n["results"])
        iso = offline.isochrone(-75.4995, 39.7005, cost_s=120.0)
        self.assertGreater(iso["reached_edges"], 0)

    def test_bbox_export_clips_edges(self):
        # box covering only the western half of the grid
        out = Path(self.tmp.name) / "west.mrgpkg.json.gz"
        meta = package.export(self.conn, self.GID, str(out),
                              bbox=[-75.501, 39.699, -75.4995, 39.702])
        self.assertLess(meta["counts"]["edges"], 7)
        self.assertGreater(meta["counts"]["edges"], 0)
        v = package.verify(str(out))
        self.assertTrue(v["ok"])

    def test_export_unknown_generation(self):
        with self.assertRaises(ValueError):
            package.export(self.conn,
                           "99999999-9999-9999-9999-999999999999",
                           str(Path(self.tmp.name) / "x.gz"))

    def test_export_bad_bbox(self):
        with self.assertRaises(ValueError):
            package.export(self.conn, self.GID,
                           str(Path(self.tmp.name) / "x.gz"),
                           bbox=[0, 0, -1, 1])

    def test_publish_records_content_addressed_key(self):
        from meridian.storage import LocalStore
        store = LocalStore(Path(self.tmp.name) / "artifacts")
        record = package.publish(self.conn, self.GID, store=store,
                                 actor="test/publish")
        self.conn.commit()
        self.assertTrue(record["key"].startswith("routing/graph/"))
        self.assertTrue(record["key"].endswith(".mrgpkg.json.gz"))
        self.assertEqual(
            record["sha256"],
            record["key"].rsplit("/", 1)[-1].split(".", 1)[0])
        self.assertNotIn("package_path", record)
        # no absolute developer path in the durable record
        for v in record.values():
            if isinstance(v, str):
                self.assertNotIn("D:", v)
                self.assertNotIn("C:", v)
                self.assertFalse(v.startswith("/Users/"))
                self.assertFalse(v.startswith("file://"))

        stored = package.package_record(self.conn, self.GID)
        self.assertEqual(stored["key"], record["key"])
        self.assertEqual(stored["counts"]["edges"], 7)

        meta, topo, _ = package.load_from_store(record, store=store)
        self.assertEqual(meta["generation_id"], self.GID)
        self.assertEqual(len(topo["edges"]), 7)

        offline = OfflineRoutingService.from_generation(
            self.conn, self.GID, store=store)
        r = offline.route([[-75.5000, 39.7005], [-75.4980, 39.7005]],
                          profile="car")
        self.assertNotIn("error", r)
        self.assertEqual(offline.package_key, record["key"])


if __name__ == "__main__":
    unittest.main()
