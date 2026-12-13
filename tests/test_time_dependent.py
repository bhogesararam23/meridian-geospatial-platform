#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import time_dependent as TD  # noqa: E402


class TimeDependentTest(unittest.TestCase):
    def test_refuses_missing_feed(self):
        r = TD.time_dependent_ready(None)
        self.assertFalse(r["ready"])
        with self.assertRaises(TD.FeedNotAdmitted):
            TD.refuse_without_feed(None)

    def test_refuses_evaluation_only(self):
        feed = {
            "dataset_id": "gtfs-x",
            "licence_domain": "evaluation_only",
            "admission_status": "admitted",
            "feed_format": "gtfs",
        }
        r = TD.time_dependent_ready(feed)
        self.assertFalse(r["ready"])

    def test_accepts_admitted_open_domain(self):
        feed = {
            "dataset_id": "agency-gtfs",
            "licence_domain": "open",
            "admission_status": "admitted",
            "feed_format": "gtfs",
        }
        r = TD.time_dependent_ready(feed)
        self.assertTrue(r["ready"])
        TD.refuse_without_feed(feed)

    def test_refuses_unknown_feed_format(self):
        feed = {
            "dataset_id": "agency-x",
            "licence_domain": "open",
            "admission_status": "admitted",
            "feed_format": "invented-csv",
        }
        r = TD.time_dependent_ready(feed)
        self.assertFalse(r["ready"])
        self.assertIn("feed_format", r["error"])

    def test_multimodal_coupling_guard(self):
        feed = {
            "dataset_id": "agency-gtfs",
            "licence_domain": "open",
            "admission_status": "admitted",
            "feed_format": "gtfs",
        }
        bad = TD.multimodal_coupling_guard(None, feed)
        self.assertFalse(bad["ok"])
        ok = TD.multimodal_coupling_guard("us-census-tiger", feed)
        self.assertTrue(ok["ok"])
        self.assertIsNone(ok["transfers"])


if __name__ == "__main__":
    unittest.main()
