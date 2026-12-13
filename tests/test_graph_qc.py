"""Unified graph QC report helpers."""
from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.graph_qc import report_from_edges, report_mrgbin  # noqa: E402


class GraphQcTest(unittest.TestCase):
    def test_from_edges_tiger_style(self):
        edges = [{"oneway": "unknown"} for _ in range(10)]
        rep = report_from_edges(edges, source="tiger")
        self.assertTrue(rep["ok"])
        self.assertTrue(rep["directionality"]["all_unknown"])
        self.assertIsNone(rep["native"])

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


if __name__ == "__main__":
    unittest.main()
