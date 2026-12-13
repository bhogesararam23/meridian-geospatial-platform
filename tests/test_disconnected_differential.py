#!/usr/bin/env python3
"""Disconnected-network routing differential helpers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import disconnected_differential as DD  # noqa: E402


class DisconnectedDifferentialTest(unittest.TestCase):
    def test_expect_unreachable_pass(self):
        rep = DD.compare_expect_unreachable({"error": "no_path"})
        self.assertTrue(rep["ok"])
        self.assertFalse(rep["reachable"])

    def test_unexpected_path(self):
        rep = DD.compare_expect_unreachable({"distance_m": 12.0})
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["mismatch"], "unexpected_path")

    def test_expect_reachable(self):
        rep = DD.compare_expect_unreachable(
            {"cost": 3.0}, expect_unreachable=False)
        self.assertTrue(rep["ok"])
        bad = DD.compare_expect_unreachable(
            {"error": "x"}, expect_unreachable=False)
        self.assertFalse(bad["ok"])

    def test_summarize(self):
        rows = [
            DD.compare_expect_unreachable({"error": "no_path"}),
            DD.compare_expect_unreachable({"distance_m": 1.0}),
        ]
        s = DD.summarize_batch(rows)
        self.assertEqual(s["ok_count"], 1)
        self.assertEqual(s["unexpected_path_count"], 1)
        self.assertFalse(s["ok"])


if __name__ == "__main__":
    unittest.main()
