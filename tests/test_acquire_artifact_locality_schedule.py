#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.artifact_locality_schedule import (  # noqa: E402
    plan_artifact_locality_schedule,
)


class ArtifactLocalityScheduleTest(unittest.TestCase):
    def test_schedules_without_bus(self):
        plan = plan_artifact_locality_schedule(
            tickets=[
                {"job_id": "j1", "kind": "extract", "region_id": "eu",
                 "idempotency_key": "k1"},
            ],
            workers=[
                {"worker_id": "w1", "capabilities": ["extract"],
                 "home_regions": ["eu"]},
            ],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertIsNone(plan["bus"])
        self.assertFalse(plan["blobs_copied"])


if __name__ == "__main__":
    unittest.main()
