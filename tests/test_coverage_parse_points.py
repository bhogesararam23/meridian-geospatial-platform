"""Unit tests for coverage.parse_points_file (no database)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.coverage import parse_points_file  # noqa: E402


class ParsePointsFileTest(unittest.TestCase):
    def test_ndjson_and_csv(self):
        text = """
# comment
{"lon": 8.54, "lat": 47.37, "cc": "CH"}
-75.5,39.7,US
-74.0,40.7
"""
        pts = parse_points_file(text)
        self.assertEqual(len(pts), 3)
        self.assertEqual(pts[0], (8.54, 47.37, "CH"))
        self.assertEqual(pts[1], (-75.5, 39.7, "US"))
        self.assertEqual(pts[2], (-74.0, 40.7, ""))


if __name__ == "__main__":
    unittest.main()
