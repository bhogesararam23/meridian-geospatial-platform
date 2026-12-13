#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.browser_range_compose import compose_browser_range  # noqa: E402


class BrowserRangeComposeTest(unittest.TestCase):
    def test_compose(self):
        out = compose_browser_range(
            release_id="rel-1",
            tileset_id="ts-eval",
            archive_id="arc-1",
            byte_length=1024,
            etag='"abc"',
            sample_digests=["aabb"],
        )
        self.assertFalse(out["activated"])
        self.assertFalse(out["timings_invented"])
        self.assertFalse(out["executed"])


if __name__ == "__main__":
    unittest.main()
