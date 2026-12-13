#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.directionality_access_compose import (  # noqa: E402
    compose_directionality_access,
)


class DirectionalityAccessComposeTest(unittest.TestCase):
    def test_compose(self):
        out = compose_directionality_access(
            graph_id="g1",
            edges=[{"oneway": "unknown", "foot": "unknown"}],
        )
        self.assertFalse(out["unknown_mapped_to_no"])
        self.assertFalse(out["attributes_invented"])


if __name__ == "__main__":
    unittest.main()