#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.cache_invalidation import (  # noqa: E402
    plan_layered_invalidation,
)


class TileCacheInvalidationTest(unittest.TestCase):
    def test_layered(self):
        plan = plan_layered_invalidation(
            tileset_id="demo",
            release_id="rel-1",
            digests=["abcd"],
            zoom_min=5,
            zoom_max=12,
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["activatable"])
        self.assertTrue(plan["client"]["invalidate_outside_zoom"])


if __name__ == "__main__":
    unittest.main()
