#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.spatial_entity_compose import (  # noqa: E402
    compose_spatial_entity_eval,
)


class SpatialEntityComposeTest(unittest.TestCase):
    def test_compose_empty_suites(self):
        out = compose_spatial_entity_eval(
            spatial_cases=[],
            entity_cases=[],
        )
        self.assertFalse(out["live_ab"])
        self.assertFalse(out["membership_invented"])
        self.assertIn("spatial_rank", out)
        self.assertIn("entity_resolution", out)


if __name__ == "__main__":
    unittest.main()
