#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.region_fingerprint_store import (  # noqa: E402
    plan_fingerprint_store_update,
)


class RegionFingerprintStoreTest(unittest.TestCase):
    def test_plan_without_write(self):
        plan = plan_fingerprint_store_update(
            store_path="fps.json",
            region_inputs=[
                {"region_id": "r1", "input_digests": {"src": "abc"}},
            ],
        )
        self.assertEqual(plan["region_count"], 1)
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["dirty_invented"])
        self.assertFalse(plan["digests_invented"])


if __name__ == "__main__":
    unittest.main()
