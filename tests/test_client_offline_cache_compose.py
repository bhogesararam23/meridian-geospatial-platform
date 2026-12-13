#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.client.offline_cache_compose import compose_offline_cache  # noqa: E402


class OfflineCacheComposeTest(unittest.TestCase):
    def test_no_webgl2_rewrite(self):
        plan = compose_offline_cache(
            release_id="r1",
            tileset_id="ts1",
            artifacts=[
                {"digest": "aaa", "bytes": 100},
                {"digest": "bbb", "bytes": 200},
            ],
            max_bytes=250,
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["rewrite_webgl2"])
        self.assertFalse(plan["activated"])
        self.assertFalse(plan["residency_invented"])


if __name__ == "__main__":
    unittest.main()
