#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.native_surface import inventory_engine_surface  # noqa: E402


class NativeSurfaceTest(unittest.TestCase):
    def test_inventory(self):
        inv = inventory_engine_surface()
        self.assertFalse(inv["simd_adopted"])
        self.assertFalse(inv["cxx_scaffold"])
        ids = {g["id"] for g in inv["groups"]}
        self.assertIn("webmercator", ids)
        prod = inventory_engine_surface(include_research=False)
        self.assertTrue(all(g["production_path"] for g in prod["groups"]))


if __name__ == "__main__":
    unittest.main()
