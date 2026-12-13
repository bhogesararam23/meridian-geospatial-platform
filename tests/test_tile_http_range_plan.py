#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.http_range_plan import (  # noqa: E402
    parse_range_header,
    plan_cdn_headers,
)


class HttpRangePlanTest(unittest.TestCase):
    def test_ranges(self):
        full = parse_range_header(None, size=100)
        self.assertEqual(full["status"], 200)
        mid = parse_range_header("bytes=10-19", size=100)
        self.assertEqual(mid["status"], 206)
        self.assertEqual(mid["length"], 10)
        self.assertEqual(mid["content_range"], "bytes 10-19/100")
        suf = parse_range_header("bytes=-5", size=100)
        self.assertEqual(suf["start"], 95)
        bad = parse_range_header("bytes=500-600", size=100)
        self.assertEqual(bad["status"], 416)

    def test_cdn_headers(self):
        h = plan_cdn_headers(etag="abc", size=42)
        self.assertIn("immutable", h["headers"]["Cache-Control"])
        self.assertEqual(h["headers"]["Accept-Ranges"], "bytes")


if __name__ == "__main__":
    unittest.main()
