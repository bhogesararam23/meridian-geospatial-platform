#!/usr/bin/env python3
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import offline_nav as ON  # noqa: E402
from meridian.routing import package  # noqa: E402


def _tiny_pkg(path: Path) -> Path:
    payload = {
        "nodes": [[0, -75.5, 39.7], [1, -75.499, 39.7]],
        "edges": [{
            "edge_id": 0, "from_node": 0, "to_node": 1,
            "coords": [[-75.5, 39.7], [-75.499, 39.7]],
            "length_m": 85.0, "road_class": "S1400", "road_kind": "road",
            "name": "T", "oneway": "no",
            "access_vehicle": "unknown", "access_bicycle": "unknown",
            "access_foot": "unknown", "maxspeed_kmh": None, "surface": None,
            "toll": None, "source_feature_id": None, "licence_domain": "open",
        }],
        "restrictions": [],
    }
    import gzip
    import json
    meta = {
        "format": package.FORMAT_ID,
        "version": package.FORMAT_VERSION,
        "generation_id": "nav-gen",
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


class OfflineNavTest(unittest.TestCase):
    def test_requires_mrgbin_and_package(self):
        r = ON.readiness({"mrgbin": True, "mrgpkg": False})
        self.assertFalse(r["ready"])
        self.assertIn("mrgpkg", r["missing_required"])

    def test_ready_with_paths(self):
        with tempfile.TemporaryDirectory() as td:
            g = Path(td) / "g.mrgbin"
            p = Path(td) / "g.mrgpkg"
            g.write_bytes(b"MRGBIN01\0")
            p.write_bytes(b"{}")
            r = ON.readiness({
                "mrgbin": g, "mrgpkg": p,
                "mralt": {"sha256": "a" * 64},
                "generation_id": "gen-1",
            })
            self.assertTrue(r["ready"])
            self.assertTrue(r["optional_present"]["mralt"])
            self.assertFalse(r["optional_present"]["ch_research"])
            self.assertEqual(r["generation_id"], "gen-1")
            with_ch = ON.readiness({
                "mrgbin": g, "mrgpkg": p, "ch_research": True,
            })
            self.assertTrue(with_ch["optional_present"]["ch_research"])
            self.assertTrue(with_ch["ready"])

    def test_graph_qc_fold_blocks_dangling(self):
        with tempfile.TemporaryDirectory() as td:
            g = Path(td) / "g.mrgbin"
            p = Path(td) / "g.mrgpkg"
            g.write_bytes(b"MRGBIN01\0")
            p.write_bytes(b"{}")
            bad = ON.readiness({
                "mrgbin": g,
                "mrgpkg": p,
                "edges": [
                    {"edge_id": 1, "from_node": 0, "to_node": 7,
                     "oneway": "no", "coords": [(0, 0), (1, 0)],
                     "length_m": 1},
                ],
                "node_records": [{"node_id": 0}, {"node_id": 1}],
            })
            self.assertFalse(bad["ready"])
            self.assertFalse(bad["graph_qc"]["ok"])
            self.assertGreater(bad["graph_qc"]["dangling"]["dangling_to"], 0)

    def test_verify_package_structure_opt_in(self):
        with tempfile.TemporaryDirectory() as td:
            g = Path(td) / "g.mrgbin"
            p = _tiny_pkg(Path(td) / "g.mrgpkg.json.gz")
            g.write_bytes(b"MRGBIN01\0")
            ok = ON.readiness({
                "mrgbin": g, "mrgpkg": p, "verify_package_structure": True,
            })
            self.assertTrue(ok["ready"], ok)
            self.assertTrue(ok["package_structure"]["ok"])
            bad_pkg = Path(td) / "bad.mrgpkg"
            bad_pkg.write_bytes(b"not-a-package")
            bad = ON.readiness({
                "mrgbin": g, "mrgpkg": bad_pkg,
                "verify_package_structure": True,
            })
            self.assertFalse(bad["ready"])
            self.assertFalse(bad["package_structure"]["ok"])


if __name__ == "__main__":
    unittest.main()
