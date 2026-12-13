#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.regional_publication import (  # noqa: E402
    plan_regional_publication,
)


class TileRegionalPublicationTest(unittest.TestCase):
    def test_plan(self):
        plan = plan_regional_publication(
            release_id="rel-1",
            region_id="6/33/21",
            digests=["abcd1234"],
        )
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["activatable"])
        self.assertTrue(plan["cdn_compatible"])
        self.assertEqual(plan["artifact_count"], 1)
        self.assertIn("immutable", plan["artifacts"][0]["headers"]["Cache-Control"])


if __name__ == "__main__":
    unittest.main()
