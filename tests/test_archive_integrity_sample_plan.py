#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.integrity_sample_plan import (  # noqa: E402
    plan_integrity_sample,
    score_integrity_sample,
)


class IntegritySamplePlanTest(unittest.TestCase):
    def test_plan_and_score(self):
        plan = plan_integrity_sample(
            ["sha256:abcd", "zzzz", "abcd", "ef01"],
            sample_limit=2,
        )
        self.assertFalse(plan["executed"])
        self.assertIsNone(plan["sample_ok"])
        self.assertFalse(plan["deletes"])
        self.assertEqual(plan["sample_count"], 2)
        self.assertFalse(score_integrity_sample(plan, {})["complete"])
        ev = {d: True for d in plan["sample"]}
        self.assertTrue(score_integrity_sample(plan, ev)["sample_ok"])


if __name__ == "__main__":
    unittest.main()
