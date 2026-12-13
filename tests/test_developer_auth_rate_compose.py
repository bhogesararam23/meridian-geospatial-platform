#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.auth_rate_compose import compose_auth_rate  # noqa: E402


class AuthRateComposeTest(unittest.TestCase):
    def test_compose(self):
        out = compose_auth_rate(scopes=["search"])
        self.assertFalse(out["keys_invented"])
        self.assertFalse(out["reserve_raised"])
        self.assertFalse(out["executed"])


if __name__ == "__main__":
    unittest.main()
