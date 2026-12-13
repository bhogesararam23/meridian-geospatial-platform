"""Unified graph QC report helpers."""
from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.graph_qc import (  # noqa: E402
    connectivity_from_edges,
    dangling_endpoint_report,
    report_from_edges,
    report_mrgbin,
    validate_edge_records,
)


class GraphQcTest(unittest.TestCase):
    def test_from_edges_tiger_style(self):
        edges = [
            {"oneway": "unknown", "coords": [(0, 0), (1, 0)], "length_m": 1.0}
            for _ in range(10)
        ]
        rep = report_from_edges(edges, source="tiger")
        self.assertTrue(rep["ok"])
        self.assertTrue(rep["directionality"]["all_unknown"])
        self.assertTrue(rep["structure"]["ok"])
        self.assertIsNone(rep["native"])
        self.assertEqual(rep["soft_mode"]["edge_count"], 10)
        self.assertEqual(rep["access"]["edge_count"], 10)
        self.assertFalse(rep["access"]["readiness"]["production_ready"])
        self.assertEqual(rep["speed_profiles"]["edge_count"], 10)
        self.assertFalse(rep["soft_mode_gate"]["any_production_ready"])
        self.assertFalse(rep["mode_profiles"]["soft_mode_production_ready"])
        self.assertGreaterEqual(rep["mode_profiles"]["profile_count"], 1)
        self.assertFalse(rep["multimodal_gate"]["production_ready"])
        self.assertEqual(rep["uncertainty"]["edge_count"], 10)
        self.assertTrue(rep["admission"]["ok"])
        self.assertIn("preserve_unknown", {
            r["id"] for r in rep["admission"]["policy"]["rules"]
        })

    def test_partition_fold_into_report(self):
        nodes = [
            {"node_id": 0, "lon": -1, "lat": -1},
            {"node_id": 1, "lon": 1, "lat": -1},
        ]
        edges = [
            {"edge_id": 1, "from_node": 0, "to_node": 1, "oneway": "no",
             "coords": [(-1, -1), (1, -1)], "length_m": 1},
        ]
        rep = report_from_edges(edges, nodes=nodes)
        self.assertTrue(rep["partition"]["ok"])
        self.assertEqual(rep["partition"]["edges_border"], 1)

    def test_restrictions_fold_into_report(self):
        edges = [
            {"edge_id": 10, "from_node": 0, "to_node": 1, "oneway": "no",
             "coords": [(0, 0), (1, 0)], "length_m": 1},
            {"edge_id": 11, "from_node": 1, "to_node": 2, "oneway": "no",
             "coords": [(1, 0), (2, 0)], "length_m": 1},
        ]
        ok = report_from_edges(edges, restrictions=[
            {"via_node": 1, "in_edge_id": 10, "out_edge_id": 11,
             "kind": "no_left_turn"},
        ])
        self.assertTrue(ok["ok"])
        self.assertTrue(ok["turn_restrictions"]["ok"])
        bad = report_from_edges(edges, restrictions=[
            {"via_node": 1, "in_edge_id": 10, "out_edge_id": 99,
             "kind": "no_left_turn"},
        ])
        self.assertFalse(bad["ok"])

    def test_connectivity_two_components(self):
        edges = [
            {"from_node": 0, "to_node": 1, "oneway": "unknown",
             "coords": [(0, 0), (1, 0)], "length_m": 1},
            {"from_node": 2, "to_node": 3, "oneway": "unknown",
             "coords": [(2, 0), (3, 0)], "length_m": 1},
        ]
        c = connectivity_from_edges(edges)
        self.assertEqual(c["components"], 2)
        self.assertEqual(c["nodes"], 4)
        rep = report_from_edges(edges)
        self.assertEqual(rep["connectivity"]["components"], 2)

    def test_validate_detects_short_geom_and_dup(self):
        edges = [
            {"edge_id": 1, "from_node": 0, "to_node": 1, "oneway": "no",
             "coords": [(0, 0)], "length_m": 1.0},
            {"edge_id": 2, "from_node": 0, "to_node": 1, "oneway": "no",
             "coords": [(0, 0), (1, 0)], "length_m": 1.0},
            {"edge_id": 3, "from_node": 1, "to_node": 0, "oneway": "no",
             "coords": [(1, 0), (0, 0)], "length_m": 1.0},
        ]
        v = validate_edge_records(edges)
        self.assertFalse(v["ok"])
        self.assertGreaterEqual(v["short_geom"], 1)
        self.assertGreaterEqual(v["duplicate_undirected_keys"], 1)

    def test_validate_detects_bad_coordinates(self):
        edges = [
            {"edge_id": 1, "from_node": 0, "to_node": 1, "oneway": "no",
             "coords": [(0.0, 0.0), (float("nan"), 1.0)], "length_m": 1.0},
            {"edge_id": 2, "from_node": 1, "to_node": 2, "oneway": "no",
             "coords": [(200.0, 0.0), (201.0, 1.0)], "length_m": 1.0},
        ]
        v = validate_edge_records(edges)
        self.assertFalse(v["ok"])
        self.assertGreaterEqual(v["nonfinite_coords"], 1)
        self.assertGreaterEqual(v["out_of_range_coords"], 1)

    def test_validate_detects_self_loops(self):
        edges = [
            {"edge_id": 1, "from_node": 0, "to_node": 0, "oneway": "no",
             "coords": [(0.0, 0.0), (0.0, 0.0)], "length_m": 0.0},
        ]
        v = validate_edge_records(edges)
        self.assertFalse(v["ok"])
        self.assertEqual(v["self_loops"], 1)
        self.assertIn(1, v["samples"]["self_loop"])

    def test_mrgbin_optional_native(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "g.mrgbin"
            edges = [(0, 1)]
            rec = struct.pack("<QIId", 1, 0, 1, 10.0)
            rec += struct.pack("<B", 0) + b"\x00\x00\x00" + b"S1400\x00\x00\x00"
            rec += struct.pack("<d", float("nan"))
            path.write_bytes(
                b"MRGBIN01" + struct.pack("<II", 2, 1) + rec)
            attrs = [{"oneway": "unknown"}]
            rep = report_mrgbin(path, edges=attrs, source="tiger")
            self.assertTrue(rep["ok"])
            self.assertTrue(rep["directionality"]["all_unknown"])
            # Native may be skipped if binary missing — still ok.
            self.assertIn("native", rep)

    def test_dangling_endpoints_and_orphan_nodes(self):
        nodes = [
            {"node_id": 0},
            {"node_id": 1},
            {"node_id": 99},  # orphan
        ]
        edges = [
            {"edge_id": 1, "from_node": 0, "to_node": 1, "oneway": "no",
             "coords": [(0, 0), (1, 0)], "length_m": 1},
            {"edge_id": 2, "from_node": 1, "to_node": 7, "oneway": "no",
             "coords": [(1, 0), (2, 0)], "length_m": 1},
            {"edge_id": 3, "from_node": 0, "to_node": 0, "oneway": "no",
             "coords": [(0, 0), (0, 0)], "length_m": 0},
        ]
        dang = dangling_endpoint_report(edges, nodes)
        self.assertFalse(dang["ok"])
        self.assertEqual(dang["dangling_to"], 1)
        self.assertEqual(dang["self_loops"], 1)
        self.assertEqual(dang["orphan_nodes"], 1)
        rep = report_from_edges(edges, nodes=nodes)
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["dangling"]["orphan_nodes"], 1)


if __name__ == "__main__":
    unittest.main()
