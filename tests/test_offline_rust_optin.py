#!/usr/bin/env python3
"""OfflineRoutingService defaults to Python; opt-in uses mrgbin when env set."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.routing.offline import OfflineRoutingService  # noqa: E402

PKG = (ROOT / "data/artifacts/routing/graph"
       / "93074ba3c727d46937b0e991b89449a257036ccd1785f9b78bcb365ee1183029.mrgpkg.json.gz")
MRG = ROOT / "data/artifacts/routing/graph/de_active.mrgbin"


class OfflineRustOptInTest(unittest.TestCase):
    def test_default_router_is_python(self):
        os.environ.pop("MERIDIAN_RUST_ROUTER", None)
        os.environ.pop("MERIDIAN_MRGBIN", None)
        if not PKG.is_file():
            self.skipTest("DE package missing")
        svc = OfflineRoutingService(str(PKG))
        self.assertIsNone(svc._maybe_rust_router())
        r = svc.route([[-75.55, 39.75], [-75.60, 39.70]],
                      profile="car", objective="shortest")
        self.assertNotIn("error", r)
        self.assertEqual(r.get("router"), "python")

    @unittest.skipUnless(
        PKG.is_file() and MRG.is_file(), "DE package/mrgbin missing")
    def test_optin_uses_rust_mrgbin(self):
        from meridian.routing import rust_router
        if rust_router.geo_bin() is None:
            self.skipTest("meridian-geo missing")
        os.environ["MERIDIAN_RUST_ROUTER"] = "1"
        os.environ["MERIDIAN_MRGBIN"] = str(MRG)
        svc = OfflineRoutingService(str(PKG))
        try:
            r = svc.route([[-75.55, 39.75], [-75.60, 39.70]],
                          profile="car", objective="shortest")
            self.assertNotIn("error", r)
            self.assertEqual(r.get("router"), "rust_mrgbin")
            self.assertTrue(any("rust mrgbin" in w for w in r["warnings"]))
            self.assertGreater(r["distance_m"], 1000)
            self.assertEqual(r["legs"][0]["geometry"]["type"], "LineString")
            rust = svc._maybe_rust_router()
            if rust is not None and Path(str(MRG) + ".nodes.json").is_file():
                self.assertTrue(rust.nodes_lonlat)
                self.assertGreater(rust.node_count, 0)
        finally:
            svc.close()
            os.environ.pop("MERIDIAN_RUST_ROUTER", None)
            os.environ.pop("MERIDIAN_MRGBIN", None)


if __name__ == "__main__":
    unittest.main()
