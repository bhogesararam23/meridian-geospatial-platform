#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.multires_plan import (  # noqa: E402
    plan_multires_pyramid,
    plan_overzoom_links,
)


class TileMultiresPlanTest(unittest.TestCase):
    def test_pyramid_and_overzoom(self):
        plan = plan_multires_pyramid(
            min_zoom=5, max_zoom=6,
            west=8.0, south=48.0, east=9.0, north=49.0,
            max_regions_per_zoom=64,
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["activatable"])
        self.assertFalse(plan["h3_s2_replaced"])
        self.assertEqual(plan["level_count"], 2)
        links = plan_overzoom_links(["6/33/21"], parent_steps=2)
        self.assertEqual(links["links"][0]["chain"][0], "6/33/21")
        self.assertGreaterEqual(len(links["links"][0]["chain"]), 2)


if __name__ == "__main__":
    unittest.main()
