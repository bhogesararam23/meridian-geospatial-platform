#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.native_coord_transform import (  # noqa: E402
    inventory_coord_transforms,
    plan_coord_transform_batch,
)


class NativeCoordTransformTest(unittest.TestCase):
    def test_inventory_retains_xyz(self):
        inv = inventory_coord_transforms()
        self.assertFalse(inv["h3_replaced_xyz"])
        self.assertFalse(inv["proj_adopted"])
        ops = {o["op"] for o in inv["ops"]}
        self.assertIn("tile_xy", ops)

    def test_batch_skips_unknown(self):
        plan = plan_coord_transform_batch(
            jobs=[
                {"job_id": "a", "op": "tile_xy", "lon": 0, "lat": 0, "z": 1},
                {"job_id": "b", "op": "epsg_magic"},
            ],
        )
        self.assertEqual(plan["job_count"], 1)
        self.assertEqual(plan["skipped_count"], 1)
        self.assertIsNone(plan["jobs"][0]["result"])


if __name__ == "__main__":
    unittest.main()
