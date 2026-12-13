#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.gateway import drain  # noqa: E402


class GatewayDrainTest(unittest.TestCase):
    def tearDown(self):
        drain.clear_drain()

    def test_begin_and_clear(self):
        self.assertFalse(drain.is_draining())
        s = drain.begin_drain()
        self.assertTrue(s["draining"])
        self.assertTrue(drain.is_draining())
        self.assertIsNotNone(s["drain_age_s"])
        c = drain.clear_drain()
        self.assertFalse(c["draining"])
        self.assertFalse(drain.is_draining())


if __name__ == "__main__":
    unittest.main()
