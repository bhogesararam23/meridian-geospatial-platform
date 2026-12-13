#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.time_dependent_plan import (  # noqa: E402
    plan_time_dependent_profiles,
)


class TimeDependentPlanTest(unittest.TestCase):
    def test_rejects_unadmitted(self):
        out = plan_time_dependent_profiles(feed=None)
        self.assertFalse(out["ok"])
        self.assertFalse(out["production_enabled"])

    def test_admits_with_descriptor(self):
        feed = {
            "dataset_id": "feed-1",
            "licence_domain": "open",
            "admission_status": "admitted",
            "feed_format": "gtfs",
        }
        out = plan_time_dependent_profiles(
            feed=feed,
            windows=[{"start": "07:00", "end": "09:00", "profile": "car"}],
        )
        self.assertTrue(out["ok"])
        self.assertEqual(out["window_count"], 1)
        self.assertFalse(out["production_enabled"])


if __name__ == "__main__":
    unittest.main()
