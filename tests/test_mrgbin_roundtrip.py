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

    def test_edge_route_bin_server_multi_query(self):
        bin_path = str(_binary())
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            gpath = td / "g.mrgbin"
            _write_tiny(gpath)
            q1 = json.dumps({
                "start_edge": 0, "start_frac": 0.5,
                "goal_edge": 1, "goal_frac": 0.5,
                "objective": "shortest",
            })
            q2 = json.dumps({
                "start_edge": 0, "start_frac": 0.2,
                "goal_edge": 0, "goal_frac": 0.7,
                "objective": "shortest",
            })
            proc = subprocess.Popen(
                [bin_path, "edge-route-bin-server", "--graph", str(gpath)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True)
            try:
                out, _err = proc.communicate(
                    q1 + "\n" + q2 + "\nquit\n", timeout=10)
            finally:
                if proc.poll() is None:
                    proc.kill()
            lines = [json.loads(ln) for ln in out.splitlines() if ln.strip()]
            self.assertTrue(lines[0].get("ready"))
            self.assertEqual(lines[0].get("edges"), 2)
            self.assertTrue(lines[1]["ok"])
            self.assertAlmostEqual(lines[1]["cost"], 100.0, places=6)
            self.assertTrue(lines[2]["ok"])
            self.assertAlmostEqual(lines[2]["cost"], 50.0, places=6)


if __name__ == "__main__":
    unittest.main()
