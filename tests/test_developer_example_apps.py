#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.example_apps import list_example_apps  # noqa: E402


class DeveloperExampleAppsTest(unittest.TestCase):
    def test_offline_filter(self):
        all_apps = list_example_apps()
        self.assertFalse(all_apps["hosted_sandbox"])
        offline = list_example_apps(offline_only=True)
        self.assertTrue(all(e["offline_fixture"] for e in offline["examples"]))
        self.assertLess(offline["example_count"], all_apps["example_count"])


if __name__ == "__main__":
    unittest.main()
