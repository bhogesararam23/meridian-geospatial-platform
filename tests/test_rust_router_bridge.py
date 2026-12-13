#!/usr/bin/env python3
"""Python keep-alive bridge to edge-route-bin-server."""
from __future__ import annotations

import json
import math
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.routing import rust_router  # noqa: E402

MAGIC = b"MRGBIN01"


def _binary() -> Path | None:
    b = rust_router.geo_bin()
    return Path(b) if b else None


def _write_tiny(path: Path) -> None:
    with open(path, "wb") as f:
        f.write(MAGIC)
        f.write(struct.pack("<II", 3, 2))
        for eid, frm, to in ((10, 0, 1), (11, 1, 2)):
            rc = b"S1400\0\0\0"
            f.write(struct.pack("<QIIdBxxx8sd", eid, frm, to, 100.0, 0, rc,
                                float("nan")))


@unittest.skipUnless(_binary() is not None, "meridian-geo binary not built")
class RustRouterBridgeTest(unittest.TestCase):
    def test_multi_query_via_bridge(self):
        with tempfile.TemporaryDirectory() as td:
            gpath = Path(td) / "g.mrgbin"
            _write_tiny(gpath)
            with rust_router.MrgbinRouter(gpath) as r:
                self.assertEqual(r.edge_count, 2)
                a = r.route(start_edge=0, start_frac=0.5,
                            goal_edge=1, goal_frac=0.5)
                b = r.route(start_edge=0, start_frac=0.2,
                            goal_edge=0, goal_frac=0.7)
            self.assertTrue(a["ok"])
            self.assertTrue(math.isclose(a["cost"], 100.0, abs_tol=1e-6))
            self.assertTrue(b["ok"])
            self.assertTrue(math.isclose(b["cost"], 50.0, abs_tol=1e-6))

    def test_restrictions_sidecar_blocks_transition(self):
        with tempfile.TemporaryDirectory() as td:
            gpath = Path(td) / "g.mrgbin"
            _write_tiny(gpath)
            side = Path(str(gpath) + ".restrictions.json")
            side.write_text(
                json.dumps({"restrictions": [[1, 10, 11, "no_straight_on"]]}),
                encoding="utf-8")
            with rust_router.MrgbinRouter(gpath) as r:
                self.assertEqual(r.restriction_count, 1)
                out = r.route(start_edge=0, start_frac=0.5,
                              goal_edge=1, goal_frac=0.5)
            self.assertFalse(out.get("ok"))

    def test_nodes_sidecar_enables_bearing_aware_pass(self):
        # Eastbound straight: no_left_turn must not block when coords present.
        with tempfile.TemporaryDirectory() as td:
            gpath = Path(td) / "g.mrgbin"
            _write_tiny(gpath)
            Path(str(gpath) + ".restrictions.json").write_text(
                json.dumps({"restrictions": [[1, 10, 11, "no_left_turn"]]}),
                encoding="utf-8")
            Path(str(gpath) + ".nodes.json").write_text(
                json.dumps({"nodes": [
                    [-75.0, 39.0], [-74.9, 39.0], [-74.8, 39.0],
                ]}),
                encoding="utf-8")
            with rust_router.MrgbinRouter(gpath) as r:
                self.assertTrue(r.nodes_lonlat)
                self.assertEqual(r.node_count, 3)
                out = r.route(start_edge=0, start_frac=0.5,
                              goal_edge=1, goal_frac=0.5)
            self.assertTrue(out.get("ok"), out)
            self.assertTrue(math.isclose(out["cost"], 100.0, abs_tol=1e-6))

    def test_flag_defaults_off(self):
        os.environ.pop("MERIDIAN_RUST_ROUTER", None)
        os.environ.pop("MERIDIAN_RUST_ROUTER_ALT", None)
        self.assertFalse(rust_router.rust_router_enabled())
        self.assertFalse(rust_router.rust_router_alt_enabled())

    def test_edge_alt_matches_dijkstra_cost(self):
        with tempfile.TemporaryDirectory() as td:
            gpath = Path(td) / "g.mrgbin"
            _write_tiny(gpath)
            with rust_router.MrgbinRouter(
                    gpath, landmarks=2, prefer_alt=True) as r:
                self.assertTrue(r.alt_ready)
                self.assertEqual(r.landmark_count, 2)
                dijk = r.route(start_edge=0, start_frac=0.5,
                               goal_edge=1, goal_frac=0.5,
                               objective="shortest", algorithm="dijkstra")
                alt = r.route(start_edge=0, start_frac=0.5,
                              goal_edge=1, goal_frac=0.5,
                              objective="shortest", algorithm="alt")
            self.assertTrue(dijk["ok"], dijk)
            self.assertTrue(alt["ok"], alt)
            self.assertEqual(alt.get("algorithm"), "edge_alt")
            self.assertTrue(math.isclose(
                float(dijk["cost"]), float(alt["cost"]), abs_tol=1e-6))
            self.assertIn("settled", alt)

    def test_alt_rejected_for_fastest(self):
        with tempfile.TemporaryDirectory() as td:
            gpath = Path(td) / "g.mrgbin"
            _write_tiny(gpath)
            with rust_router.MrgbinRouter(
                    gpath, landmarks=2, prefer_alt=True) as r:
                out = r.route(start_edge=0, start_frac=0.5,
                              goal_edge=1, goal_frac=0.5,
                              objective="fastest", algorithm="alt")
            self.assertFalse(out.get("ok"))
            self.assertEqual(out.get("error"), "alt_shortest_only")

    def test_alt_table_sidecar_roundtrip(self):
        bin_path = _binary()
        self.assertIsNotNone(bin_path)
        with tempfile.TemporaryDirectory() as td:
            gpath = Path(td) / "g.mrgbin"
            apath = Path(td) / "t.mralt"
            _write_tiny(gpath)
            import subprocess
            proc = subprocess.run(
                [str(bin_path), "write-alt-mrgbin",
                 "--graph", str(gpath), "--out", str(apath),
                 "--landmarks", "2"],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(apath.is_file())
            with rust_router.MrgbinRouter(
                    gpath, alt_table_path=apath, prefer_alt=True) as r:
                self.assertTrue(r.alt_ready)
                out = r.route(start_edge=0, start_frac=0.5,
                              goal_edge=1, goal_frac=0.5,
                              objective="shortest", algorithm="alt")
            self.assertTrue(out.get("ok"), out)
            self.assertEqual(out.get("algorithm"), "edge_alt")

    def test_alt_table_auto_discover_next_to_graph(self):
        bin_path = _binary()
        self.assertIsNotNone(bin_path)
        with tempfile.TemporaryDirectory() as td:
            gpath = Path(td) / "g.mrgbin"
            apath = gpath.with_suffix(".mralt")
            _write_tiny(gpath)
            import subprocess
            proc = subprocess.run(
                [str(bin_path), "write-alt-mrgbin",
                 "--graph", str(gpath), "--out", str(apath),
                 "--landmarks", "2"],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            # No explicit alt_table_path — bridge should find g.mralt.
            with rust_router.MrgbinRouter(gpath, prefer_alt=True) as r:
                self.assertEqual(Path(r.alt_table_path), apath)
                self.assertTrue(r.alt_ready)
                out = r.route(start_edge=0, start_frac=0.5,
                              goal_edge=1, goal_frac=0.5,
                              objective="shortest", algorithm="alt")
            self.assertTrue(out.get("ok"), out)

    def test_path_from_rust_segments_assembles(self):
        from meridian.routing import engine, network, service

        D = 0.001
        feats = [
            {"parts": [[(0, 0), (D, 0)]], "attrs": {
                "name": "A", "road_class": "S1400", "road_kind": "road",
                "oneway": "no", "access_vehicle": "yes",
                "access_bicycle": "yes", "access_foot": "yes",
                "maxspeed_kmh": None, "surface": None, "toll": None,
                "source_feature_id": "t1", "licence_domain": "open"}},
            {"parts": [[(D, 0), (2 * D, 0)]], "attrs": {
                "name": "B", "road_class": "S1400", "road_kind": "road",
                "oneway": "no", "access_vehicle": "yes",
                "access_bicycle": "yes", "access_foot": "yes",
                "maxspeed_kmh": None, "surface": None, "toll": None,
                "source_feature_id": "t2", "licence_domain": "open"}},
        ]
        topo = network.build_topology(feats)
        g = engine.RoutingGraph.from_topology(topo, "car", "shortest")
        # Synthetic rust result matching topo edge ids
        e0, e1 = g.edges[0]["edge_id"], g.edges[1]["edge_id"]
        rust = {
            "ok": True,
            "cost": 0.5 * g.edges[0]["length_m"] + 0.5 * g.edges[1]["length_m"],
            "path": [e0, e1],
            "segments": [
                {"edge_index": 0, "edge_id": e0, "f0": 0.5, "f1": 1.0},
                {"edge_index": 1, "edge_id": e1, "f0": 0.0, "f1": 0.5},
            ],
        }
        path = rust_router.path_from_rust_result(g, rust)
        self.assertIsNotNone(path)
        asm = service.assemble_route(g, path)
        self.assertGreater(asm["distance_m"], 0)
        self.assertEqual(asm["geometry"]["type"], "LineString")
        self.assertGreaterEqual(len(asm["geometry"]["coordinates"]), 2)


if __name__ == "__main__":
    unittest.main()
