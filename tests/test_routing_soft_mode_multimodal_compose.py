#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.soft_mode_multimodal_compose import (  # noqa: E402
    compose_soft_mode_multimodal,
)


class SoftModeMultimodalComposeTest(unittest.TestCase):
    def test_compose_refuses(self):
        out = compose_soft_mode_multimodal(edges=[])
        self.assertFalse(out["production_ready"])
        self.assertFalse(out["sidewalks_invented"])
        self.assertFalse(out["cycleways_invented"])


if __name__ == "__main__":
    unittest.main()
