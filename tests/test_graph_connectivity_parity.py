#!/usr/bin/env python3
"""CI wrapper: Python vs Rust undirected connectivity on a tiny MRGBIN."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "benchmarks"))


@unittest.skipUnless(
    os.environ.get("MERIDIAN_GEO_BIN")
    or (ROOT / "native/rust/meridian-geo/target/release/meridian-geo").is_file()
    or (ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe").is_file(),
    "meridian-geo release binary not built",
)
class GraphConnectivityParityTest(unittest.TestCase):
    def test_tiny_fixture_match(self):
        from graph_connectivity_parity import write_tiny_and_compare

        self.assertEqual(write_tiny_and_compare(), 0)

    def test_tiny_scc_oneway_chain(self):
        from graph_connectivity_parity import write_tiny_scc_and_compare

        self.assertEqual(write_tiny_scc_and_compare(), 0)


if __name__ == "__main__":
    unittest.main()
