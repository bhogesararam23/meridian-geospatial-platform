#!/usr/bin/env python3
"""Python keep-alive bridge to edge-route-bin-server."""
from __future__ import annotations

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

    def test_flag_defaults_off(self):
        os.environ.pop("MERIDIAN_RUST_ROUTER", None)
        self.assertFalse(rust_router.rust_router_enabled())


if __name__ == "__main__":
    unittest.main()
