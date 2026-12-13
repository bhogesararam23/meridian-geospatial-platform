#!/usr/bin/env python3
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import offline_nav as ON  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
