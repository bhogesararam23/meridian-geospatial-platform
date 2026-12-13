#!/usr/bin/env python3
"""MRGBIN01 tiny roundtrip via Rust edge-route-bin."""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MAGIC = b"MRGBIN01"


def _binary() -> Path | None:
    env = os.environ.get("MERIDIAN_GEO_BIN")
    if env and Path(env).is_file():
        return Path(env)
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


def _write_tiny(path: Path) -> None:
    # 3 nodes, 2 edges length 100
    with open(path, "wb") as f:
        f.write(MAGIC)
        f.write(struct.pack("<II", 3, 2))
        for eid, frm, to in ((10, 0, 1), (11, 1, 2)):
            rc = b"S1400\0\0\0"
            f.write(struct.pack("<QIIdBxxx8sd", eid, frm, to, 100.0, 0, rc,
                                float("nan")))


@unittest.skipUnless(_binary() is not None, "meridian-geo binary not built")
class MrgbinRoundtripTest(unittest.TestCase):
    def test_edge_route_bin_two_edge(self):
        bin_path = str(_binary())
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            gpath = td / "g.mrgbin"
            qpath = td / "q.json"
            _write_tiny(gpath)
            qpath.write_text(json.dumps({
                "start_edge": 0, "start_frac": 0.5,
                "goal_edge": 1, "goal_frac": 0.5,
                "objective": "shortest",
            }), encoding="utf-8")
            out = json.loads(subprocess.check_output(
                [bin_path, "edge-route-bin", "--graph", str(gpath),
                 "--query", str(qpath)]))
            self.assertTrue(out["ok"])
            self.assertAlmostEqual(out["cost"], 100.0, places=6)
            self.assertEqual(out["path"], [10, 11])


if __name__ == "__main__":
    unittest.main()
