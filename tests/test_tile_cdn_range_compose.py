#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.cdn_range_compose import plan_cdn_range_compose  # noqa: E402


class CdnRangeComposeTest(unittest.TestCase):
    def test_no_activation(self):
        dig = "ab" + ("c" * 62)
        plan = plan_cdn_range_compose(
            release_id="r1",
            region_id="eu",
            archive_id="arc-1",
            byte_length=4096,
            etag=dig,
            digests=[dig],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["activated"])
        self.assertFalse(plan["cdn_invented"])
        self.assertFalse(plan["executed"])


if __name__ == "__main__":
    unittest.main()
