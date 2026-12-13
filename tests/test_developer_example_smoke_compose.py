#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.example_smoke_compose import (  # noqa: E402
    compose_example_smoke,
)


class ExampleSmokeComposeTest(unittest.TestCase):
    def test_compose(self):
        out = compose_example_smoke(
            fixtures=[{
                "fixture_id": "health",
                "path": "/v1/health",
                "method": "GET",
                "status": 200,
            }],
        )
        self.assertFalse(out["executed"])
        self.assertFalse(out["results_invented"])
        self.assertFalse(out["hosted_sandbox"])
        self.assertFalse(out["reserve_raised"])


if __name__ == "__main__":
    unittest.main()
