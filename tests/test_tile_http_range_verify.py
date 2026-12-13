#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.http_range_verify import plan_range_verify_chain  # noqa: E402


class HttpRangeVerifyTest(unittest.TestCase):
    def test_plans_206_without_activation(self):
        plan = plan_range_verify_chain(
            archive_id="arc-1",
            byte_length=4096,
            etag="abc",
            ranges=[{"start": 0, "end": 99}],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["activated"])
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["range_requests"][0]["expected_status"], 206)

    def test_refuses_activated(self):
        plan = plan_range_verify_chain(
            archive_id="arc-1",
            byte_length=10,
            etag="x",
            activated=True,
        )
        self.assertFalse(plan["ok"])
        self.assertEqual(plan["reason"], "activation_forbidden")


if __name__ == "__main__":
    unittest.main()
