#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.locality_bind import (  # noqa: E402
    assign_regions_from_registry,
    register_payload_from_point,
)


class AcquireLocalityBindTest(unittest.TestCase):
    def test_register_and_assign(self):
        payload = register_payload_from_point(
            worker_id="w-ber", lon=13.4, lat=52.5, base_zoom=6)
        self.assertIn("home_regions", payload["meta"])
        plan = assign_regions_from_registry(
            region_ids=payload["meta"]["home_regions"][:1] + ["6/0/0"],
            workers=[{
                "worker_id": "w-ber",
                "meta": payload["meta"],
                "live": True,
            }],
        )
        self.assertGreaterEqual(plan["assignment_count"], 1)
        self.assertIn("6/0/0", plan["unassigned"])


if __name__ == "__main__":
    unittest.main()
