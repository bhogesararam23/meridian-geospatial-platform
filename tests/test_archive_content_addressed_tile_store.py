#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.content_addressed_tile_store import (  # noqa: E402
    plan_tile_cas_puts,
    tile_cas_key,
)


class ContentAddressedTileStoreTest(unittest.TestCase):
    def test_key_and_plan(self):
        dig = "a" * 64
        k = tile_cas_key(f"sha256:{dig}")
        self.assertIn(dig[:2], k["key"])
        plan = plan_tile_cas_puts([dig, "bb" + "c" * 62])
        self.assertEqual(plan["key_count"], 2)
        self.assertFalse(plan["activatable"])
        self.assertFalse(plan["executed"])


if __name__ == "__main__":
    unittest.main()
