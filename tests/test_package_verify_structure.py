#!/usr/bin/env python3
"""Isolated package.verify_structure tests (no PostGIS import)."""
from __future__ import annotations

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import package  # noqa: E402


NODES = [[0, -75.5000, 39.7000], [1, -75.4990, 39.7000]]
EDGES = [
    {"edge_id": 0, "from_node": 0, "to_node": 1,
     "coords": [[-75.5000, 39.7000], [-75.4990, 39.7000]],
     "length_m": 85.0, "road_class": "S1400", "road_kind": "road",
     "name": "Test St", "oneway": "no",
     "access_vehicle": "unknown", "access_bicycle": "unknown",
     "access_foot": "unknown", "maxspeed_kmh": None, "surface": None,
     "toll": None, "source_feature_id": None,
     "licence_domain": "open"},
]


def _write_pkg(path: Path, *, edges=None, restrictions=None) -> Path:
    payload = {
        "nodes": NODES,
        "edges": edges if edges is not None else EDGES,
        "restrictions": restrictions if restrictions is not None else [],
    }
    meta = {
        "format": package.FORMAT_ID,
        "version": package.FORMAT_VERSION,
        "generation_id": "struct-gen",
        "licence_domains": ["open"],
        "payload_sha256": package._sha256(payload),
    }
    doc = {
        "format": package.FORMAT_ID,
        "version": package.FORMAT_VERSION,
        "meta": meta,
        "payload": payload,
    }
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(doc, f)
    return path


class PackageVerifyStructureTest(unittest.TestCase):
    def test_ok_package(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write_pkg(Path(td) / "ok.mrgpkg.json.gz")
            rep = package.verify_structure(str(path))
            self.assertTrue(rep["ok"], rep)
            self.assertTrue(rep["integrity"]["ok"])
            self.assertTrue(rep["edge_qc"]["ok"])
            self.assertEqual(rep["directionality"]["edge_count"], 1)

    def test_detects_bad_coords(self):
        with tempfile.TemporaryDirectory() as td:
            bad_edges = [{
                **EDGES[0],
                "coords": [[-75.5, 39.7], [200.0, 39.7]],
            }]
            path = _write_pkg(Path(td) / "bad.mrgpkg.json.gz", edges=bad_edges)
            rep = package.verify_structure(str(path))
            self.assertFalse(rep["ok"])
            self.assertGreaterEqual(rep["edge_qc"]["out_of_range_coords"], 1)


if __name__ == "__main__":
    unittest.main()
