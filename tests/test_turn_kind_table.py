"""Table-driven turn_kind expectations shared with Rust edge_route tests."""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.engine import turn_kind  # noqa: E402


class TurnKindTableTest(unittest.TestCase):
    def test_table(self):
        cases = [
            (0.0, "straight"),
            (15.0, "straight"),
            (-15.0, "straight"),
            (45.0, "slight_right"),
            (-45.0, "slight_left"),
            (90.0, "turn_right"),
            (-90.0, "turn_left"),
            (120.0, "turn_right"),
            (-120.0, "turn_left"),
            (160.0, "uturn"),
            (-160.0, "uturn"),
            (180.0, "uturn"),
        ]
        for delta, expect in cases:
            with self.subTest(delta=delta):
                self.assertEqual(turn_kind(delta), expect)

    def test_east_south_is_right(self):
        # Approach east, depart south → positive delta → right
        from meridian.routing.engine import _bearing
        b_in = _bearing((-75.0, 39.0), (-74.9, 39.0))
        b_out = _bearing((-74.9, 39.0), (-74.9, 38.9))
        delta = (b_out - b_in + 180) % 360 - 180
        self.assertGreater(delta, 0)
        self.assertEqual(turn_kind(delta), "turn_right")


if __name__ == "__main__":
    unittest.main()
