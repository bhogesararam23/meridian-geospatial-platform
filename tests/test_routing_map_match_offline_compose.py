#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.map_match_offline_compose import (  # noqa: E402
    compose_map_match_offline,
)


class MapMatchOfflineComposeTest(unittest.TestCase):
    def test_compose_refuses(self):
        out = compose_map_match_offline(package_id="pkg-1")
        self.assertFalse(out["production_wired"])
        self.assertFalse(out["publishable"])
        self.assertIn("map_match", out)
        self.assertIn("offline_package", out)


if __name__ == "__main__":
    unittest.main()
