#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.distributed_observability import (  # noqa: E402
    plan_distributed_observability,
)


class DistributedObservabilityTest(unittest.TestCase):
    def test_incomplete_without_evidence(self):
        plan = plan_distributed_observability(
            services=["gateway", "acquire_scheduler"],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["complete"])
        self.assertFalse(plan["executed"])
        self.assertFalse(plan["scrape_targets_invented"])
        self.assertIsNone(plan["bus"])


if __name__ == "__main__":
    unittest.main()
