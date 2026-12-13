#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.deterministic_publish import (  # noqa: E402
    plan_deterministic_publish,
)


class DeterministicPublishTest(unittest.TestCase):
    def test_no_activation(self):
        plan = plan_deterministic_publish(
            release_id="r1",
            tileset_id="ts1",
            region_id="eu",
            tile_entries=[
                {"z": 1, "x": 0, "y": 0, "digest": "abc"},
            ],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["activated"])
        self.assertFalse(plan["digests_invented"])
        self.assertFalse(plan["executed"])


if __name__ == "__main__":
    unittest.main()
