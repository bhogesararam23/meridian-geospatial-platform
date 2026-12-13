#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.artifact_locality import (  # noqa: E402
    plan_artifact_placement,
)


class ArtifactLocalityTest(unittest.TestCase):
    def test_places_on_home_worker(self):
        plan = plan_artifact_placement(
            region_digests={
                "6/33/21": ["sha256:aaa", "bbb"],
                "6/0/0": ["ccc"],
            },
            workers=[{
                "worker_id": "w1",
                "home_regions": ["6/33/21"],
            }],
        )
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["placed_digest_count"], 2)
        self.assertEqual(plan["unplaced_count"], 1)
        self.assertEqual(len(plan["by_worker"]["w1"]), 2)


if __name__ == "__main__":
    unittest.main()
