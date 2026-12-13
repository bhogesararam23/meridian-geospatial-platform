#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.client.artifact_cache_plan import plan_cache_residency  # noqa: E402


class ArtifactCachePlanTest(unittest.TestCase):
    def test_budget(self):
        arts = [
            {"digest": "a" * 64, "bytes": 50, "priority": 1},
            {"digest": "b" * 64, "bytes": 40, "priority": 10},
            {"digest": "c" * 64, "bytes": 30, "priority": 5},
        ]
        plan = plan_cache_residency(arts, max_bytes=70)
        self.assertEqual(plan["keep_count"], 2)
        self.assertEqual(plan["keep"][0]["digest"], "b" * 64)
        self.assertEqual(plan["used_bytes"], 70)


if __name__ == "__main__":
    unittest.main()
