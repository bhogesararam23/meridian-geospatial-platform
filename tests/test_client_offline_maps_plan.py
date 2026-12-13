#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.client.offline_maps_plan import (  # noqa: E402
    plan_offline_maps_pack,
)


class ClientOfflineMapsPlanTest(unittest.TestCase):
    def test_pack_under_budget(self):
        plan = plan_offline_maps_pack(
            release_id="r1",
            tileset_id="demo",
            artifacts=[
                {"digest": "a" * 64, "bytes": 100, "priority": 2},
                {"digest": "b" * 64, "bytes": 100, "priority": 1},
            ],
            max_bytes=150,
            sample_xyz=["6/33/21.mvt"],
        )
        self.assertFalse(plan["activatable"])
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["residency"]["keep_count"], 1)


if __name__ == "__main__":
    unittest.main()
